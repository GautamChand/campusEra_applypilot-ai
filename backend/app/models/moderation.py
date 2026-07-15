"""
Hill Talks — Moderation & Report Models
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, DateTime, Text, Float, ForeignKey,
    Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.core.database import Base
import enum


class ReportStatus(str, enum.Enum):
    PENDING = "pending"
    REVIEWED = "reviewed"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ReportType(str, enum.Enum):
    USER = "user"
    POST = "post"
    COMMENT = "comment"
    MESSAGE = "message"


class Report(Base):
    __tablename__ = "reports"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reporter_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reported_type = Column(SAEnum(ReportType), nullable=False)
    reported_id = Column(UUID(as_uuid=True), nullable=False)
    reason = Column(Text, nullable=False)
    details = Column(Text, nullable=True)
    status = Column(SAEnum(ReportStatus), default=ReportStatus.PENDING, nullable=False)
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    resolution_note = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    reporter = relationship("User", foreign_keys=[reporter_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])


class ModerationAction(str, enum.Enum):
    AUTO_APPROVED = "auto_approved"
    AUTO_REJECTED = "auto_rejected"
    FLAGGED_FOR_REVIEW = "flagged_for_review"
    MANUAL_APPROVED = "manual_approved"
    MANUAL_REJECTED = "manual_rejected"


class ModerationLog(Base):
    __tablename__ = "moderation_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    post_id = Column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action = Column(SAEnum(ModerationAction), nullable=False)
    text_score = Column(Float, nullable=True)  # 0.0 to 1.0 toxicity score
    image_score = Column(Float, nullable=True)  # 0.0 to 1.0 NSFW score
    details = Column(JSONB, nullable=True)  # Detailed breakdown from AI service
    flagged_categories = Column(JSONB, nullable=True)  # e.g., ["hate_speech", "harassment"]
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    post = relationship("Post", back_populates="moderation_logs")
    reviewer = relationship("User")
