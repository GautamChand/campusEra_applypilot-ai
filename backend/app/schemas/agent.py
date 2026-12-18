"""
Hill Talks — Agent Schemas
Request/response models for the AI Job Agent API.
"""

from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict
from datetime import datetime


# ---- Requests ----

class ConnectEmailRequest(BaseModel):
    email: EmailStr
    app_password: str
    provider: str = "gmail"  # "gmail" or "outlook"


class DirectApplyUrlRequest(BaseModel):
    job_url: str
    company: str = ""
    job_title: str = ""
    dry_run: bool = False
    custom_cover_letter: Optional[str] = None


class ScanInboxRequest(BaseModel):
    since_days: int = 7
    max_emails: int = 50


class ApplyJobRequest(BaseModel):
    scanned_job_id: str
    custom_cover_letter: Optional[str] = None


class ApplyAllRequest(BaseModel):
    """Apply to top N jobs from scan results."""
    top_n: int = 10


class UpdateAgentSettingsRequest(BaseModel):
    mode: Optional[str] = None  # silent (Total Automation), smart (Semi Mode), manual (Total Control)
    daily_limit: Optional[int] = None
    auto_apply_delay_minutes: Optional[int] = None
    auto_apply_delay_hours: Optional[float] = None
    is_active: Optional[bool] = None
    filter_keywords: Optional[List[str]] = None
    autofill_profile: Optional[Dict] = None


class ApproveRejectRequest(BaseModel):
    action: str  # "approve", "dry_run", "reject", or "mark_applied"
    custom_cover_letter: Optional[str] = None


# ---- Responses ----

class ScannedJobResponse(BaseModel):
    id: str
    email_subject: str
    sender_email: Optional[str] = None
    job_title: Optional[str] = None
    company: Optional[str] = None
    skills: List[str] = []
    deadline: Optional[str] = None
    days_until_deadline: Optional[int] = None
    apply_email: Optional[str] = None
    apply_link: Optional[str] = None
    job_type: Optional[str] = None
    location: Optional[str] = None
    stipend: Optional[str] = None
    match_score: float = 0.0
    skill_score: float = 0.0
    deadline_score: float = 0.0
    matching_skills: List[str] = []
    status: str = "pending"
    ask_expires_at: Optional[str] = None
    scanned_at: Optional[str] = None


class ApplicationResponse(BaseModel):
    id: str
    job_title: str
    company: str
    applied_to_email: str
    apply_url: Optional[str] = None
    mode_used: Optional[str] = None
    match_score: float = 0.0
    status: str = "sent"
    cover_letter: Optional[str] = None
    error_message: Optional[str] = None
    applied_at: Optional[str] = None


class AgentSettingsResponse(BaseModel):
    email: str
    provider: str = "gmail"
    mail_connected: bool = False
    mode: str = "smart"
    daily_limit: int = 10
    auto_apply_delay_minutes: int = 240
    auto_apply_delay_hours: float = 4.0
    is_active: bool = True
    filter_keywords: List[str] = []
    autofill_profile: Dict = {}
    total_scanned: int = 0
    total_applied: int = 0
    today_applied: int = 0


class ScanResultResponse(BaseModel):
    total_scanned: int = 0
    job_emails_found: int = 0
    jobs: List[ScannedJobResponse] = []


class AgentDashboardResponse(BaseModel):
    settings: AgentSettingsResponse
    pending_jobs: List[ScannedJobResponse] = []
    recent_applications: List[ApplicationResponse] = []
