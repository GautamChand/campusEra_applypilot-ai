"""
Hill Talks — Messages API Router (REST)
Conversation management and message history.
WebSocket handler is in api/websocket/chat.py
"""

import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, and_

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User, Block
from app.models.message import (
    Conversation, ConversationMember, Message, MessageReaction,
    ConversationType, ConversationMemberRole, MessageType,
)
from app.models.notification import Notification, NotificationType
from app.schemas.message import (
    CreateDirectConversationRequest, CreateGroupConversationRequest,
    ConversationResponse, ConversationListResponse, ConversationMemberResponse,
    SendMessageRequest, MessageResponse, MessageListResponse,
    MessageReactionResponse, AddReactionRequest,
)

router = APIRouter(prefix="/conversations", tags=["Messages"])


async def _build_conversation_response(
    conversation: Conversation,
    current_user_id: uuid.UUID,
    db: AsyncSession,
) -> ConversationResponse:
    """Build ConversationResponse with members, last message, and unread count."""
    # Members
    members_result = await db.execute(
        select(ConversationMember).where(ConversationMember.conversation_id == conversation.id)
    )
    members = members_result.scalars().all()

    member_responses = []
    for m in members:
        user = (await db.execute(select(User).where(User.id == m.user_id))).scalar_one_or_none()
        if user:
            await db.refresh(user, ["profile"])
            member_responses.append(ConversationMemberResponse(
                id=m.id,
                user_id=user.id,
                username=user.username,
                display_name=user.profile.display_name if user.profile else None,
                avatar_url=user.profile.avatar_url if user.profile else None,
                role=m.role.value,
                last_read_at=m.last_read_at,
            ))

    # Last message
    last_msg_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(desc(Message.created_at))
        .limit(1)
    )
    last_msg = last_msg_result.scalar_one_or_none()
    last_message = None
    if last_msg:
        sender = (await db.execute(select(User).where(User.id == last_msg.sender_id))).scalar_one_or_none()
        last_message = MessageResponse(
            id=last_msg.id,
            conversation_id=last_msg.conversation_id,
            sender_id=last_msg.sender_id,
            sender_username=sender.username if sender else None,
            content=last_msg.content,
            message_type=last_msg.message_type.value,
            created_at=last_msg.created_at,
        )

    # Unread count
    current_member = next((m for m in members if m.user_id == current_user_id), None)
    unread_count = 0
    if current_member and current_member.last_read_at:
        unread_count = (await db.execute(
            select(func.count()).select_from(Message).where(
                Message.conversation_id == conversation.id,
                Message.created_at > current_member.last_read_at,
                Message.sender_id != current_user_id,
            )
        )).scalar() or 0
    elif current_member:
        unread_count = (await db.execute(
            select(func.count()).select_from(Message).where(
                Message.conversation_id == conversation.id,
                Message.sender_id != current_user_id,
            )
        )).scalar() or 0

    return ConversationResponse(
        id=conversation.id,
        type=conversation.type.value,
        name=conversation.name,
        avatar_url=conversation.avatar_url,
        members=member_responses,
        last_message=last_message,
        unread_count=unread_count,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


@router.get("/", response_model=ConversationListResponse)
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all conversations for the current user."""
    # Get conversation IDs where user is a member
    member_result = await db.execute(
        select(ConversationMember.conversation_id)
        .where(ConversationMember.user_id == current_user.id)
    )
    conversation_ids = [row[0] for row in member_result.all()]

    if not conversation_ids:
        return ConversationListResponse(conversations=[], total=0)

    result = await db.execute(
        select(Conversation)
        .where(Conversation.id.in_(conversation_ids))
        .order_by(desc(Conversation.updated_at))
    )
    conversations = result.scalars().all()

    responses = []
    for conv in conversations:
        responses.append(await _build_conversation_response(conv, current_user.id, db))

    return ConversationListResponse(
        conversations=responses,
        total=len(responses),
    )


@router.post("/direct", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_direct_conversation(
    request: CreateDirectConversationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create or get a direct conversation with another user."""
    if request.user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot message yourself")

    # Check target exists
    target = (await db.execute(select(User).where(User.id == request.user_id))).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    # Check block
    block = (await db.execute(
        select(Block).where(
            ((Block.blocker_id == current_user.id) & (Block.blocked_id == request.user_id)) |
            ((Block.blocker_id == request.user_id) & (Block.blocked_id == current_user.id))
        )
    )).scalar_one_or_none()
    if block:
        raise HTTPException(status_code=403, detail="Cannot message this user")

    # Check if direct conversation already exists
    my_convos = await db.execute(
        select(ConversationMember.conversation_id)
        .where(ConversationMember.user_id == current_user.id)
    )
    my_convo_ids = [row[0] for row in my_convos.all()]

    if my_convo_ids:
        their_convos = await db.execute(
            select(ConversationMember.conversation_id)
            .where(
                ConversationMember.user_id == request.user_id,
                ConversationMember.conversation_id.in_(my_convo_ids),
            )
        )
        shared_ids = [row[0] for row in their_convos.all()]

        for cid in shared_ids:
            conv = (await db.execute(
                select(Conversation).where(
                    Conversation.id == cid,
                    Conversation.type == ConversationType.DIRECT,
                )
            )).scalar_one_or_none()
            if conv:
                return await _build_conversation_response(conv, current_user.id, db)

    # Create new direct conversation
    conversation = Conversation(
        type=ConversationType.DIRECT,
        created_by=current_user.id,
    )
    db.add(conversation)
    await db.flush()

    # Add members
    db.add(ConversationMember(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role=ConversationMemberRole.MEMBER,
    ))
    db.add(ConversationMember(
        conversation_id=conversation.id,
        user_id=request.user_id,
        role=ConversationMemberRole.MEMBER,
    ))
    await db.flush()

    return await _build_conversation_response(conversation, current_user.id, db)


@router.post("/group", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_group_conversation(
    request: CreateGroupConversationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a group conversation."""
    conversation = Conversation(
        type=ConversationType.GROUP,
        name=request.name,
        created_by=current_user.id,
    )
    db.add(conversation)
    await db.flush()

    # Add creator as owner
    db.add(ConversationMember(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role=ConversationMemberRole.OWNER,
    ))

    # Add other members
    for user_id in request.member_ids:
        if user_id == current_user.id:
            continue
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user:
            db.add(ConversationMember(
                conversation_id=conversation.id,
                user_id=user_id,
                role=ConversationMemberRole.MEMBER,
            ))
    await db.flush()

    return await _build_conversation_response(conversation, current_user.id, db)


@router.get("/{conversation_id}/messages", response_model=MessageListResponse)
async def get_messages(
    conversation_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get message history for a conversation."""
    # Verify membership
    member = (await db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == current_user.id,
        )
    )).scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this conversation")

    offset = (page - 1) * page_size

    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(desc(Message.created_at))
        .offset(offset)
        .limit(page_size)
    )
    messages = result.scalars().all()

    total = (await db.execute(
        select(func.count()).select_from(Message)
        .where(Message.conversation_id == conversation_id)
    )).scalar() or 0

    message_responses = []
    for msg in messages:
        sender = (await db.execute(select(User).where(User.id == msg.sender_id))).scalar_one_or_none()
        await db.refresh(sender, ["profile"]) if sender else None

        # Reactions
        reactions_result = await db.execute(
            select(MessageReaction).where(MessageReaction.message_id == msg.id)
        )
        reactions = reactions_result.scalars().all()
        reaction_responses = []
        for r in reactions:
            r_user = (await db.execute(select(User).where(User.id == r.user_id))).scalar_one_or_none()
            reaction_responses.append(MessageReactionResponse(
                id=r.id,
                user_id=r.user_id,
                username=r_user.username if r_user else "unknown",
                emoji=r.emoji,
            ))

        message_responses.append(MessageResponse(
            id=msg.id,
            conversation_id=msg.conversation_id,
            sender_id=msg.sender_id,
            sender_username=sender.username if sender else None,
            sender_avatar=sender.profile.avatar_url if sender and sender.profile else None,
            content=msg.content,
            message_type=msg.message_type.value,
            file_url=msg.file_url,
            file_name=msg.file_name,
            file_size=msg.file_size,
            is_edited=msg.is_edited,
            is_deleted=msg.is_deleted,
            reactions=reaction_responses,
            created_at=msg.created_at,
        ))

    return MessageListResponse(
        messages=message_responses,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(offset + page_size) < total,
    )


@router.post("/{conversation_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: uuid.UUID,
    request: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a message to a conversation (REST fallback — prefer WebSocket)."""
    # Verify membership
    member = (await db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == current_user.id,
        )
    )).scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this conversation")

    message = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        content=request.content,
        message_type=MessageType(request.message_type),
        file_url=request.file_url,
        file_name=request.file_name,
    )
    db.add(message)

    # Update conversation timestamp
    conv = (await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )).scalar_one()
    from datetime import datetime, timezone
    conv.updated_at = datetime.now(timezone.utc)

    await db.flush()
    await db.refresh(current_user, ["profile"])

    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_id=current_user.id,
        sender_username=current_user.username,
        sender_avatar=current_user.profile.avatar_url if current_user.profile else None,
        content=message.content,
        message_type=message.message_type.value,
        file_url=message.file_url,
        file_name=message.file_name,
        created_at=message.created_at,
    )


@router.post("/messages/{message_id}/react", status_code=status.HTTP_201_CREATED)
async def add_reaction(
    message_id: uuid.UUID,
    request: AddReactionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a reaction to a message."""
    msg = (await db.execute(select(Message).where(Message.id == message_id))).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    # Verify membership
    member = (await db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == msg.conversation_id,
            ConversationMember.user_id == current_user.id,
        )
    )).scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this conversation")

    existing = (await db.execute(
        select(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == current_user.id,
            MessageReaction.emoji == request.emoji,
        )
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Reaction already exists")

    reaction = MessageReaction(
        message_id=message_id,
        user_id=current_user.id,
        emoji=request.emoji,
    )
    db.add(reaction)

    return {"message": "Reaction added"}
