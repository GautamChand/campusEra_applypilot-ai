"""
Hill Talks — Agent Models
Stores email credentials, scanned jobs, and application history.
"""

import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, DateTime, Text, Float, Integer,
    ForeignKey, Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.core.database import Base


class AgentMode(str, enum.Enum):
    SILENT = "silent"     # Mode 1: Total Automation — agent applies automatically
    SMART = "smart"       # Mode 2: Semi Mode — wait N hours for user, then auto-apply
    MANUAL = "manual"     # Mode 3: Total Control — agent never auto-applies


class AgentConfig(Base):
    """User's agent configuration and encrypted email credentials."""
    __tablename__ = "agent_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    email_address = Column(String(255), nullable=False)
    # Encrypted with Fernet (enc:v1:...) via app.core.security.encrypt_secret (Text to fit OAuth tokens)
    encrypted_password = Column(Text, nullable=False)
    provider = Column(String(50), default="gmail")
    mode = Column(String(20), default="smart", nullable=False)
    daily_limit = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    auto_apply_delay_minutes = Column(Integer, default=240)  # Default 4 hours for Semi Mode
    filter_keywords = Column(JSONB, default=list)  # Extra filter keywords
    autofill_profile = Column(JSONB, default=dict)  # User form-filling defaults (LinkedIn, GitHub, CGPA, address, etc.)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    user = relationship("User", backref="agent_config")
    scanned_jobs = relationship("ScannedJob", back_populates="agent_config", cascade="all, delete-orphan")
    applications = relationship("AgentApplication", back_populates="agent_config", cascade="all, delete-orphan")


class JobScanStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"    # User approved auto-apply
    REJECTED = "rejected"    # User declined
    AUTO_APPLIED = "auto_applied"  # Applied after timeout (SMART mode)
    APPLIED = "applied"      # Applied by user action
    EXPIRED = "expired"      # Deadline passed
    SKIPPED = "skipped"      # Low match score, skipped


class ScannedJob(Base):
    """Job parsed from email, awaiting user action."""
    __tablename__ = "scanned_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_config_id = Column(
        UUID(as_uuid=True), ForeignKey("agent_configs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    email_subject = Column(Text, nullable=False)
    sender_email = Column(String(255))
    job_title = Column(String(255))
    company = Column(String(255))
    requirements = Column(JSONB, default=list)
    skills = Column(JSONB, default=list)
    deadline = Column(String(100), nullable=True)
    days_until_deadline = Column(Integer, nullable=True)
    apply_email = Column(String(255))
    apply_link = Column(Text, nullable=True)
    job_type = Column(String(50))
    location = Column(String(255), nullable=True)
    stipend = Column(String(100), nullable=True)
    match_score = Column(Float, default=0.0)
    skill_score = Column(Float, default=0.0)
    deadline_score = Column(Float, default=0.0)
    matching_skills = Column(JSONB, default=list)
    status = Column(String(20), default="pending", nullable=False)
    ask_expires_at = Column(DateTime(timezone=True), nullable=True)  # When SMART mode timeout expires
    scanned_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    agent_config = relationship("AgentConfig", back_populates="scanned_jobs")


class ApplicationStatus(str, enum.Enum):
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    REPLIED = "replied"


class AgentApplication(Base):
    """Record of an auto-applied job application."""
    __tablename__ = "agent_applications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_config_id = Column(
        UUID(as_uuid=True), ForeignKey("agent_configs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    scanned_job_id = Column(
        UUID(as_uuid=True), ForeignKey("scanned_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=False)
    applied_to_email = Column(String(255), nullable=False)
    cover_letter = Column(Text)
    match_score = Column(Float, default=0.0)
    status = Column(String(20), default="sent")
    error_message = Column(Text, nullable=True)
    applied_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    agent_config = relationship("AgentConfig", back_populates="applications")
    scanned_job = relationship("ScannedJob")
