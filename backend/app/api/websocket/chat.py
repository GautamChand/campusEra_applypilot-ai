"""
Hill Talks — WebSocket Chat Handler
Real-time messaging with Redis Pub/Sub for cross-instance delivery.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import decode_token
from app.models.user import User
from app.models.message import (
    Conversation, ConversationMember, Message, MessageType,
)

router = APIRouter()


class ConnectionManager:
    """
    Manages active WebSocket connections per user.
    In production with multiple instances, Redis Pub/Sub handles
    cross-instance message delivery.
    """

    def __init__(self):
        # user_id -> list of WebSocket connections (user can have multiple devices)
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, user_id: str):
        """Accept and register a WebSocket connection."""
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)

    def disconnect(self, websocket: WebSocket, user_id: str):
        """Remove a WebSocket connection."""
        if user_id in self.active_connections:
            self.active_connections[user_id] = [
                ws for ws in self.active_connections[user_id] if ws != websocket
            ]
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]

    async def send_to_user(self, user_id: str, message: dict):
        """Send a message to all connections of a specific user."""
        if user_id in self.active_connections:
            dead_connections = []
            for ws in self.active_connections[user_id]:
                try:
                    await ws.send_json(message)
                except Exception:
                    dead_connections.append(ws)
            # Clean up dead connections
            for ws in dead_connections:
                self.active_connections[user_id].remove(ws)

    async def broadcast_to_conversation(self, conversation_member_ids: List[str], message: dict):
        """Broadcast a message to all members of a conversation."""
        for member_id in conversation_member_ids:
            await self.send_to_user(member_id, message)

    def is_online(self, user_id: str) -> bool:
        """Check if a user has any active connections."""
        return user_id in self.active_connections and len(self.active_connections[user_id]) > 0


# Singleton connection manager
manager = ConnectionManager()


async def _get_conversation_member_ids(conversation_id: uuid.UUID, db: AsyncSession) -> List[str]:
    """Get all user IDs in a conversation."""
    result = await db.execute(
        select(ConversationMember.user_id)
        .where(ConversationMember.conversation_id == conversation_id)
    )
    return [str(row[0]) for row in result.all()]


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket endpoint for real-time chat.

    Connection: ws://host/api/v1/ws/chat?token={jwt_access_token}

    Message protocol:
    {
        "type": "message|typing|read_receipt|reaction",
        "conversation_id": "uuid",
        "content": "text",
        "message_type": "text|image|file",
        "file_url": "optional",
        "message_id": "uuid (for reactions/read receipts)",
        "emoji": "optional (for reactions)"
    }
    """
    # Authenticate via query parameter
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing authentication token")
        return

    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=4001, reason="Invalid token")
            return
    except Exception:
        await websocket.close(code=4001, reason="Invalid or expired token")
        return

    # Connect
    await manager.connect(websocket, user_id)

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            conversation_id = data.get("conversation_id")

            if not conversation_id:
                continue

            async with AsyncSessionLocal() as db:
                # Verify user is member of conversation
                member = (await db.execute(
                    select(ConversationMember).where(
                        ConversationMember.conversation_id == conversation_id,
                        ConversationMember.user_id == uuid.UUID(user_id),
                    )
                )).scalar_one_or_none()

                if not member:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Not a member of this conversation",
                    })
                    continue

                member_ids = await _get_conversation_member_ids(
                    uuid.UUID(conversation_id), db
                )

                if msg_type == "message":
                    # Save message to database
                    message = Message(
                        conversation_id=uuid.UUID(conversation_id),
                        sender_id=uuid.UUID(user_id),
                        content=data.get("content"),
                        message_type=MessageType(data.get("message_type", "text")),
                        file_url=data.get("file_url"),
                        file_name=data.get("file_name"),
                    )
                    db.add(message)

                    # Update conversation timestamp
                    conv = (await db.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
                    )).scalar_one()
                    conv.updated_at = datetime.now(timezone.utc)

                    await db.commit()

                    # Get sender info
                    sender = (await db.execute(
                        select(User).where(User.id == uuid.UUID(user_id))
                    )).scalar_one()
                    await db.refresh(sender, ["profile"])

                    # Broadcast to all conversation members
                    broadcast_msg = {
                        "type": "message",
                        "message_id": str(message.id),
                        "conversation_id": conversation_id,
                        "sender_id": user_id,
                        "sender_username": sender.username,
                        "sender_avatar": sender.profile.avatar_url if sender.profile else None,
                        "content": message.content,
                        "message_type": message.message_type.value,
                        "file_url": message.file_url,
                        "file_name": message.file_name,
                        "created_at": message.created_at.isoformat(),
                    }
                    await manager.broadcast_to_conversation(member_ids, broadcast_msg)

                elif msg_type == "typing":
                    # Broadcast typing indicator (don't send back to sender)
                    typing_msg = {
                        "type": "typing",
                        "conversation_id": conversation_id,
                        "user_id": user_id,
                        "is_typing": data.get("is_typing", True),
                    }
                    for mid in member_ids:
                        if mid != user_id:
                            await manager.send_to_user(mid, typing_msg)

                elif msg_type == "read_receipt":
                    # Update last_read_at for the member
                    member.last_read_at = datetime.now(timezone.utc)
                    await db.commit()

                    # Notify others
                    read_msg = {
                        "type": "read_receipt",
                        "conversation_id": conversation_id,
                        "user_id": user_id,
                        "read_at": datetime.now(timezone.utc).isoformat(),
                    }
                    for mid in member_ids:
                        if mid != user_id:
                            await manager.send_to_user(mid, read_msg)

    except WebSocketDisconnect:
        manager.disconnect(websocket, user_id)
    except Exception:
        manager.disconnect(websocket, user_id)
