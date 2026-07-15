"""
Hill Talks — Messaging Pydantic Schemas
"""

from typing import Optional, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field


# ==============================
# Conversation Schemas
# ==============================

class CreateDirectConversationRequest(BaseModel):
    user_id: UUID  # The other user to start DM with


class CreateGroupConversationRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    member_ids: List[UUID] = Field(..., min_length=1)


class ConversationMemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    role: str
    last_read_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ConversationResponse(BaseModel):
    id: UUID
    type: str
    name: Optional[str] = None
    avatar_url: Optional[str] = None
    members: List[ConversationMemberResponse] = []
    last_message: Optional["MessageResponse"] = None
    unread_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationListResponse(BaseModel):
    conversations: List[ConversationResponse]
    total: int


# ==============================
# Message Schemas
# ==============================

class SendMessageRequest(BaseModel):
    content: Optional[str] = Field(None, max_length=5000)
    message_type: str = "text"
    file_url: Optional[str] = None
    file_name: Optional[str] = None


class MessageReactionResponse(BaseModel):
    id: UUID
    user_id: UUID
    username: str
    emoji: str

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_id: Optional[UUID] = None
    sender_username: Optional[str] = None
    sender_avatar: Optional[str] = None
    content: Optional[str] = None
    message_type: str
    file_url: Optional[str] = None
    file_name: Optional[str] = None
    file_size: Optional[str] = None
    is_edited: bool = False
    is_deleted: bool = False
    reactions: List[MessageReactionResponse] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageListResponse(BaseModel):
    messages: List[MessageResponse]
    total: int
    page: int
    page_size: int
    has_next: bool


class AddReactionRequest(BaseModel):
    emoji: str = Field(..., min_length=1, max_length=10)


# ==============================
# WebSocket Message Protocol
# ==============================

class WSMessage(BaseModel):
    """WebSocket message protocol for real-time chat."""
    type: str  # "message", "typing", "read_receipt", "reaction", "online_status"
    conversation_id: Optional[UUID] = None
    content: Optional[str] = None
    message_type: str = "text"
    file_url: Optional[str] = None
    message_id: Optional[UUID] = None  # For reactions and read receipts
    emoji: Optional[str] = None  # For reactions


# Resolve forward reference
ConversationResponse.model_rebuild()
