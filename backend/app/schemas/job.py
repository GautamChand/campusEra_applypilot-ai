"""
Hill Talks — Job & Resume Schemas
Phase 2: AI Job Agent
"""

from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, Field
from uuid import UUID


# ---- Job Schemas ----

class JobCreate(BaseModel):
    title: str = Field(..., max_length=200)
    company: str = Field(..., max_length=200)
    description: str
    location: Optional[str] = None
    job_type: str = "full_time"
    category: str = "other"
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    experience_min_years: int = 0
    campus: Optional[str] = None
    application_url: Optional[str] = None
    deadline: Optional[datetime] = None
    is_remote: bool = False


class JobUpdate(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    job_type: Optional[str] = None
    category: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    experience_min_years: Optional[int] = None
    campus: Optional[str] = None
    application_url: Optional[str] = None
    deadline: Optional[datetime] = None
    is_remote: Optional[bool] = None
    is_active: Optional[bool] = None


class JobResponse(BaseModel):
    id: UUID
    employer_id: UUID
    employer_username: Optional[str] = None
    employer_display_name: Optional[str] = None
    title: str
    company: str
    description: str
    location: Optional[str] = None
    job_type: str
    category: str
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    experience_min_years: int = 0
    campus: Optional[str] = None
    application_url: Optional[str] = None
    deadline: Optional[datetime] = None
    is_active: bool = True
    is_remote: bool = False
    views_count: int = 0
    applications_count: int = 0
    created_at: datetime
    # ATS match info (populated when user has a resume)
    ats_score: Optional[float] = None
    matching_skills: Optional[List[str]] = None

    class Config:
        from_attributes = True


class JobListResponse(BaseModel):
    jobs: List[JobResponse]
    total: int
    page: int
    has_more: bool


# ---- Application Schemas ----

class ApplicationCreate(BaseModel):
    resume_id: Optional[UUID] = None
    cover_letter: Optional[str] = None


class ApplicationResponse(BaseModel):
    id: UUID
    job_id: UUID
    job_title: Optional[str] = None
    company: Optional[str] = None
    user_id: UUID
    username: Optional[str] = None
    resume_id: Optional[UUID] = None
    cover_letter: Optional[str] = None
    status: str
    ats_score: Optional[float] = None
    applied_at: datetime

    class Config:
        from_attributes = True


class ApplicationStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None


# ---- Resume Schemas ----

class ResumeResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    file_url: str
    file_type: str
    extracted_skills: List[str] = []
    extracted_education: List[Dict] = []
    extracted_experience: List[Dict] = []
    is_primary: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class ResumeListResponse(BaseModel):
    resumes: List[ResumeResponse]
    total: int


class ATSAnalysisRequest(BaseModel):
    job_id: UUID


class ATSAnalysisResponse(BaseModel):
    ats_score: float
    matching_skills: List[str] = []
    missing_skills: List[str] = []
    recommendations: List[str] = []
    section_scores: Dict[str, float] = {}
