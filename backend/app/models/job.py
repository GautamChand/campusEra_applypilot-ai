"""
Hill Talks — Job & Resume Models
Phase 2: AI Job Agent
"""

import uuid
import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Text, Float, Boolean, DateTime,
    ForeignKey, Enum, JSON, Integer,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class JobType(str, enum.Enum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    INTERNSHIP = "internship"
    CONTRACT = "contract"
    FREELANCE = "freelance"


class JobCategory(str, enum.Enum):
    ENGINEERING = "engineering"
    MANAGEMENT = "management"
    DESIGN = "design"
    MARKETING = "marketing"
    RESEARCH = "research"
    TEACHING = "teaching"
    GOVERNMENT = "government"
    HEALTHCARE = "healthcare"
    FINANCE = "finance"
    OTHER = "other"


class ApplicationStatus(str, enum.Enum):
    APPLIED = "applied"
    REVIEWING = "reviewing"
    SHORTLISTED = "shortlisted"
    REJECTED = "rejected"
    ACCEPTED = "accepted"


class Job(Base):
    """Job listing posted by faculty, admin, alumni, or employers."""
    __tablename__ = "jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    employer_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False, index=True)
    company = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    location = Column(String(200))
    job_type = Column(Enum(JobType), default=JobType.FULL_TIME, nullable=False)
    category = Column(Enum(JobCategory), default=JobCategory.OTHER, nullable=False)
    salary_min = Column(Integer, nullable=True)
    salary_max = Column(Integer, nullable=True)
    required_skills = Column(JSON, default=list)  # ["Python", "React", ...]
    preferred_skills = Column(JSON, default=list)
    experience_min_years = Column(Integer, default=0)
    campus = Column(String(50), nullable=True)  # Target specific campus or null for all
    application_url = Column(String(500), nullable=True)  # External application link
    deadline = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True)
    is_remote = Column(Boolean, default=False)
    views_count = Column(Integer, default=0)
    applications_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    employer = relationship("User", backref="posted_jobs")
    applications = relationship("JobApplication", back_populates="job", cascade="all, delete-orphan")


class JobApplication(Base):
    """Student application to a job listing."""
    __tablename__ = "job_applications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    resume_id = Column(UUID(as_uuid=True), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    cover_letter = Column(Text, nullable=True)
    status = Column(Enum(ApplicationStatus), default=ApplicationStatus.APPLIED, nullable=False)
    ats_score = Column(Float, nullable=True)  # Cached ATS score at time of application
    notes = Column(Text, nullable=True)  # Employer notes
    applied_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    job = relationship("Job", back_populates="applications")
    user = relationship("User", backref="job_applications")
    resume = relationship("Resume", backref="applications")


class Resume(Base):
    """User-uploaded resume with AI-extracted metadata."""
    __tablename__ = "resumes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)  # e.g., "Software Engineer Resume"
    file_url = Column(String(500), nullable=False)
    file_type = Column(String(20), nullable=False)  # "pdf" or "docx"
    parsed_text = Column(Text, nullable=True)  # Full extracted text from document
    extracted_skills = Column(JSON, default=list)  # ["Python", "Machine Learning", ...]
    extracted_education = Column(JSON, default=list)  # [{"degree": "B.Tech", "institution": "..."}]
    extracted_experience = Column(JSON, default=list)  # [{"title": "Intern", "company": "..."}]
    ats_scores = Column(JSON, default=dict)  # {job_id: {score: 0.85, ...}}
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    user = relationship("User", backref="resumes")
