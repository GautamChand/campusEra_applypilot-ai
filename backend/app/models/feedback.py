"""
Hill Talks / ApplyPilot AI — Feedback & Dynamic Runtime Config Models
Enables live user bug reports, status tracking, and zero-redeploy runtime config updates.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.core.database import Base


class UserFeedback(Base):
    """User-submitted bug reports, portal failures, and feature feedback."""
    __tablename__ = "user_feedback"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    user_email = Column(String(255), nullable=True)
    username = Column(String(100), nullable=True)
    category = Column(String(50), default="bug", nullable=False)  # bug, portal_issue, feature, ui
    severity = Column(String(20), default="medium", nullable=False)  # low, medium, high, critical
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    page_url = Column(Text, nullable=True)
    user_agent = Column(Text, nullable=True)
    context_json = Column(JSONB, default=dict)
    status = Column(String(30), default="open", nullable=False, index=True)  # open, investigating, fixed, wont_fix
    admin_note = Column(Text, nullable=True)
    resolved_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class DynamicConfig(Base):
    """Dynamic runtime key-value configuration editable from Admin without redeploying."""
    __tablename__ = "dynamic_configs"

    key = Column(String(100), primary_key=True)
    value = Column(JSONB, default=dict, nullable=False)
    description = Column(Text, nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
