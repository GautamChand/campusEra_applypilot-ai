"""
Hill Talks — Notification Model
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, DateTime, ForeignKey, Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.core.database import Base
import enum


class NotificationType(str, enum.Enum):
    LIKE = "like"
    COMMENT = "comment"
    FOLLOW = "follow"
    MENTION = "mention"
    MESSAGE = "message"
    MODERATION = "moderation"
    SYSTEM = "system"


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipient_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    type = Column(SAEnum(NotificationType), nullable=False)
    entity_id = Column(UUID(as_uuid=True), nullable=True)  # ID of the related entity (post, comment, etc.)
    entity_type = Column(String(50), nullable=True)  # "post", "comment", "conversation"
    message = Column(String(500), nullable=True)  # Human-readable notification text
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    recipient = relationship("User", back_populates="notifications_received", foreign_keys=[recipient_id])
    actor = relationship("User", foreign_keys=[actor_id])
