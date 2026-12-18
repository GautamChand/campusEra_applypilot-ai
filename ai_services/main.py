"""
Hill Talks — AI Service (Decoupled Microservice)
Provider abstraction pattern for moderation, resume analysis, and navigation.

Architecture:
- This service runs as its own container, separate from the FastAPI backend.
- The backend communicates with this service via internal REST API.
- All AI features use offline open-source models by default.
- Provider abstraction allows swapping in cloud LLMs (Gemini/OpenAI)
  later without changing the rest of the application.
"""

import os
import io
from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from typing import Optional, List, Dict

from providers import get_moderation_provider
from resume_provider import get_resume_provider

app = FastAPI(
    title="Hill Talks AI Service",
    description="Decoupled AI microservice for content moderation, resume analysis, and navigation.",
    version="2.0.0",
)


# ==============================
# Health Check
# ==============================

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "ai-service",
        "provider": os.environ.get("AI_PROVIDER", "offline"),
        "features": ["moderation", "resume_analysis", "email_job_agent"],
    }


# ==============================
# Content Moderation API
# ==============================

class ModerationRequest(BaseModel):
    text: Optional[str] = None
    image_url: Optional[str] = None


class ModerationResponse(BaseModel):
    is_safe: bool
    text_score: float = 0.0
    image_score: float = 0.0
    flagged_categories: List[str] = []
    action: str = "approved"
    details: Dict = {}


@app.post("/api/moderate", response_model=ModerationResponse)
async def moderate_content(request: ModerationRequest):
    """
    Moderate text and/or image content.
    Returns safety scores and recommended action.
    """
    provider = get_moderation_provider()
    result = provider.moderate(text=request.text, image_url=request.image_url)
    return result


# ==============================
# Resume Analysis API (Phase 2)
# ==============================

class ResumeAnalysisRequest(BaseModel):
    resume_text: str
    resume_skills: List[str] = []
    job_description: str
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    job_title: str = ""


class ResumeAnalysisResponse(BaseModel):
    ats_score: float = 0.0
    matching_skills: List[str] = []
    missing_skills: List[str] = []
    recommendations: List[str] = []
    section_scores: Dict[str, float] = {}


@app.post("/api/analyze-resume", response_model=ResumeAnalysisResponse)
async def analyze_resume(request: ResumeAnalysisRequest):
    """Analyze resume against job description and return ATS score with recommendations."""
    provider = get_resume_provider()
    result = provider.analyze(
        resume_text=request.resume_text,
        resume_skills=request.resume_skills,
        job_description=request.job_description,
        required_skills=request.required_skills,
        preferred_skills=request.preferred_skills,
        job_title=request.job_title,
    )
    return result


# ==============================
# Skill Extraction API (Phase 2)
# ==============================

class SkillExtractionRequest(BaseModel):
    file_url: Optional[str] = None
    file_base64: Optional[str] = None
    file_type: Optional[str] = None
    text: Optional[str] = None


class SkillExtractionResponse(BaseModel):
    skills: List[str] = []
    education: List[Dict] = []
    experience: List[Dict] = []
    parsed_text: str = ""


@app.post("/api/extract-skills", response_model=SkillExtractionResponse)
async def extract_skills(request: SkillExtractionRequest):
    """
    Extract skills, education, and experience from resume text or document.
    If file_url is provided, the text should be pre-extracted by the backend.
    """
    provider = get_resume_provider()

    text = request.text or ""

    # If file_base64 provided, decode directly (works without S3/MinIO)
    if not text and request.file_base64:
        try:
            import base64
            file_bytes = base64.b64decode(request.file_base64)
            text = _extract_text_from_bytes(file_bytes, request.file_type or "pdf")
        except Exception:
            text = ""

    # If no text provided but file_url given, try to download and parse
    if not text and request.file_url and request.file_url.startswith("http"):
        try:
            import httpx
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(request.file_url)
                if resp.status_code == 200:
                    file_bytes = resp.content
                    text = _extract_text_from_bytes(file_bytes, request.file_type or "pdf")
        except Exception:
            text = ""

    if not text:
        return SkillExtractionResponse()

    result = provider.extract_skills(text)
    return result


def _extract_text_from_bytes(file_bytes: bytes, file_type: str) -> str:
    """Extract text from PDF or DOCX bytes."""
    if file_type == "pdf":
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(io.BytesIO(file_bytes))
            text_parts = []
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
            return "\n".join(text_parts)
        except Exception:
            return ""
    elif file_type == "docx":
        try:
            from docx import Document
            doc = Document(io.BytesIO(file_bytes))
            return "\n".join(para.text for para in doc.paragraphs if para.text.strip())
        except Exception:
            return ""
    return ""


# ==============================
# Resume Summary Generation (Phase 2)
# ==============================

class SummaryRequest(BaseModel):
    skills: List[str] = []
    experience: List[Dict] = []
    job_title: str = ""


class SummaryResponse(BaseModel):
    summary: str = ""


@app.post("/api/generate-summary", response_model=SummaryResponse)
async def generate_summary(request: SummaryRequest):
    """Generate a professional summary based on skills and experience."""
    skills_str = ", ".join(request.skills[:10]) if request.skills else "various technologies"
    exp_count = len(request.experience)

    if request.job_title:
        summary = (
            f"Results-driven {request.job_title} with expertise in {skills_str}. "
            f"Experienced professional with {exp_count} role{'s' if exp_count != 1 else ''} "
            f"demonstrating strong technical and analytical abilities. "
            f"Passionate about delivering high-quality solutions and continuous learning."
        )
    else:
        summary = (
            f"Motivated professional with expertise in {skills_str}. "
            f"Proven track record across {exp_count} role{'s' if exp_count != 1 else ''} "
            f"with a focus on innovation and results. "
            f"Seeking opportunities to contribute and grow."
        )

    return SummaryResponse(summary=summary)


# ==============================
# Navigation API (Phase 3 placeholder)
# ==============================

class NavigationRequest(BaseModel):
    start_node: str
    end_node: str
    accessible_only: bool = False


class NavigationResponse(BaseModel):
    path: List[str] = []
    distance: float = 0.0
    estimated_time_minutes: float = 0.0
    instructions: List[str] = []


@app.post("/api/navigate", response_model=NavigationResponse)
async def navigate(request: NavigationRequest):
    """Calculate navigation route (Phase 3)."""
    return NavigationResponse(
        path=[],
        instructions=["Phase 3: Navigation engine coming soon"],
    )


# ==============================
# Email Job Agent API (Phase 3)
# ==============================

from email_agent import email_agent
from cover_letter import cover_letter_engine


class EmailConnectRequest(BaseModel):
    email: str
    app_password: str


class InboxScanRequest(BaseModel):
    email: str
    app_password: str
    since_days: int = 7
    max_emails: int = 50


class MatchRankRequest(BaseModel):
    jobs: List[Dict]
    resume_skills: List[str]


class CoverLetterRequest(BaseModel):
    job_title: str
    company: str
    user_name: str
    user_email: str
    user_phone: str = ""
    user_skills: List[str] = []
    user_experience: List[str] = []
    user_education: str = "B.Tech"
    user_campus: str = ""
    job_skills: List[str] = []
    availability: str = "immediately"


class SendApplicationRequest(BaseModel):
    sender_email: str
    sender_password: str
    to_email: str
    job_title: str
    company: str
    cover_letter: str
    user_name: str = ""
    resume_base64: Optional[str] = None
    resume_filename: str = "resume.pdf"


@app.post("/api/agent/connect")
async def agent_connect_email(request: EmailConnectRequest):
    """Test Gmail connection with App Password."""
    result = email_agent.connect(request.email, request.app_password)
    email_agent.disconnect()
    return result


@app.post("/api/agent/scan-inbox")
async def agent_scan_inbox(request: InboxScanRequest):
    """Scan Gmail inbox for job-related emails."""
    result = email_agent.scan_inbox(
        email_address=request.email,
        app_password=request.app_password,
        since_days=request.since_days,
        max_emails=request.max_emails,
    )
    return result


@app.post("/api/agent/match-rank")
async def agent_match_rank(request: MatchRankRequest):
    """Score and rank scanned jobs against user's resume skills."""
    ranked = email_agent.match_and_rank(request.jobs, request.resume_skills)
    return {"success": True, "ranked_jobs": ranked}


@app.post("/api/agent/generate-cover-letter")
async def agent_generate_cover_letter(request: CoverLetterRequest):
    """Generate a cover letter from template with dynamic fields."""
    cover_letter = cover_letter_engine.generate(
        job_title=request.job_title,
        company=request.company,
        user_name=request.user_name,
        user_email=request.user_email,
        user_phone=request.user_phone,
        user_skills=request.user_skills,
        user_experience=request.user_experience,
        user_education=request.user_education,
        user_campus=request.user_campus,
        job_skills=request.job_skills,
        availability=request.availability,
    )
    email_subject = cover_letter_engine.generate_email_subject(
        request.job_title, request.user_name
    )
    return {
        "success": True,
        "cover_letter": cover_letter,
        "email_subject": email_subject,
    }


@app.post("/api/agent/send-application")
async def agent_send_application(request: SendApplicationRequest):
    """Send a job application email with optional resume attachment."""
    import base64

    resume_bytes = None
    if request.resume_base64:
        try:
            resume_bytes = base64.b64decode(request.resume_base64)
        except Exception:
            return {"success": False, "error": "Invalid resume base64 data"}

    applicant_name = request.user_name or request.sender_email.split("@")[0]
    email_subject = cover_letter_engine.generate_email_subject(
        request.job_title, applicant_name
    )
    email_body = cover_letter_engine.generate_application_email_body(
        job_title=request.job_title,
        company=request.company,
        user_name=applicant_name,
        cover_letter=request.cover_letter,
    )

    result = email_agent.send_application(
        sender_email=request.sender_email,
        sender_password=request.sender_password,
        to_email=request.to_email,
        subject=email_subject,
        body=email_body,
        resume_bytes=resume_bytes,
        resume_filename=request.resume_filename,
    )
    return result


# ==============================
# Browser Automation Agent API
# ==============================

from browser_agent import browser_agent


class BrowserSetupRequest(BaseModel):
    headed: bool = True
    user_id: Optional[str] = None


class SaveSessionsRequest(BaseModel):
    user_id: Optional[str] = None


class BrowserApplyRequest(BaseModel):
    user_id: Optional[str] = None
    job_url: str
    first_name: str
    last_name: str
    email: str
    phone: str = ""
    linkedin: str = ""
    github: str = ""
    website: str = ""
    location: str = ""
    education: str = ""
    university: str = ""
    degree: str = ""
    major: str = ""
    graduation_year: str = ""
    cgpa: str = ""
    current_company: str = ""
    current_title: str = ""
    experience_years: str = ""
    skills: List[str] = []
    salary_expectation: str = "Negotiable"
    notice_period: str = "Immediate"
    start_date: str = "Immediately"
    work_authorization: str = "Yes"
    require_sponsorship: str = "No"
    willing_to_relocate: str = "Yes"
    gender: str = "Prefer not to say"
    cover_letter: str = ""
    resume_path: str = ""
    resume_base64: Optional[str] = None
    resume_filename: str = "resume.pdf"
    company: str = ""
    job_title: str = ""
    address: str = ""
    city: str = ""
    state: str = ""
    postal_code: str = ""
    country: str = "India"
    dry_run: bool = False
    # For CAPTCHA email notifications
    sender_email: str = ""
    sender_password: str = ""


class DetectATSRequest(BaseModel):
    url: str


@app.post("/api/agent/setup-browser")
async def agent_setup_browser(request: BrowserSetupRequest):
    """Launch headed browser for manual login to job portals."""
    result = await browser_agent.setup_sessions(headed=request.headed, user_id=request.user_id)
    return result


@app.post("/api/agent/save-sessions")
async def agent_save_sessions(request: Optional[SaveSessionsRequest] = None):
    """Save browser sessions and close setup browser."""
    user_id = request.user_id if request else None
    result = await browser_agent.save_and_close_setup(user_id=user_id)
    return result


class AuthenticatePortalRequest(BaseModel):
    user_id: Optional[str] = None
    portal: str  # Google, LinkedIn, Microsoft
    email: str
    password: str
    otp_code: Optional[str] = ""


class ImportCookiesRequest(BaseModel):
    user_id: Optional[str] = None
    cookies: list[dict]


@app.post("/api/agent/authenticate-portal")
async def agent_authenticate_portal(request: AuthenticatePortalRequest):
    """Automate headless sign-in for Google/LinkedIn/Microsoft and save session state."""
    result = await browser_agent.authenticate_portal(
        portal=request.portal,
        email=request.email,
        password=request.password,
        otp_code=request.otp_code or "",
        user_id=request.user_id,
    )
    return result


@app.post("/api/agent/import-cookies")
async def agent_import_cookies(request: ImportCookiesRequest):
    """Directly import browser session cookies."""
    result = await browser_agent.import_cookies(request.cookies, user_id=request.user_id)
    return result


@app.get("/api/agent/browser-status")
async def agent_browser_status(user_id: Optional[str] = None):
    """Check browser session status and logged-in portals."""
    result = await browser_agent.check_session_status(user_id=user_id)
    return result


@app.post("/api/agent/browser-apply")
async def agent_browser_apply(request: BrowserApplyRequest):
    """Apply to a job via browser automation."""
    import base64
    import tempfile
    import os

    # Handle resume: save base64 to temp file if provided
    resume_path = request.resume_path
    temp_resume = None

    if request.resume_base64 and not resume_path:
        try:
            resume_bytes = base64.b64decode(request.resume_base64)
            temp_resume = tempfile.NamedTemporaryFile(
                delete=False, suffix=f"_{request.resume_filename}",
                dir="/app/resumes"
            )
            temp_resume.write(resume_bytes)
            temp_resume.close()
            resume_path = temp_resume.name
        except Exception as e:
            return {"success": False, "error": f"Failed to save resume: {e}"}

    # Build user_data dict from the actual user's profile
    user_data = {
        "first_name": request.first_name,
        "last_name": request.last_name,
        "email": request.email,
        "phone": request.phone,
        "linkedin": request.linkedin,
        "github": request.github,
        "website": request.website,
        "location": request.location,
        "education": request.education,
        "university": request.university,
        "degree": request.degree,
        "major": request.major,
        "graduation_year": request.graduation_year,
        "cgpa": request.cgpa,
        "current_company": request.current_company,
        "current_title": request.current_title,
        "experience_years": request.experience_years,
        "skills": request.skills,
        "salary_expectation": request.salary_expectation,
        "notice_period": request.notice_period,
        "start_date": request.start_date,
        "work_authorization": request.work_authorization,
        "require_sponsorship": request.require_sponsorship,
        "willing_to_relocate": request.willing_to_relocate,
        "gender": request.gender,
        "company": request.company,
        "job_title": request.job_title,
        "address": request.address,
        "city": request.city or request.location,
        "state": request.state,
        "postal_code": request.postal_code,
        "country": request.country or "India",
    }

    result = await browser_agent.apply_to_job(
        job_url=request.job_url,
        user_data=user_data,
        resume_path=resume_path or "",
        cover_letter=request.cover_letter,
        sender_email=request.sender_email,
        sender_password=request.sender_password,
        user_id=request.user_id,
        dry_run=request.dry_run,
    )

    # Cleanup temp resume file
    if temp_resume:
        try:
            os.unlink(temp_resume.name)
        except Exception:
            pass

    return result


@app.post("/api/agent/detect-ats")
async def agent_detect_ats(request: DetectATSRequest):
    """Detect the ATS platform from a job URL."""
    from ats_engines import router
    engine_name = router.get_engine_name(request.url)
    return {
        "url": request.url,
        "ats_engine": engine_name,
        "supported": engine_name != "GenericFormEngine",
    }


# ==============================
# Resolve Apply Link
# ==============================

class ResolveApplyLinkRequest(BaseModel):
    sender_email: str = ""
    job_title: str = ""
    company: str = ""
    email_subject: str = ""


# Maps sender domains to their job portal search/browse URLs
SENDER_PORTAL_SEARCH_MAP = {
    "unstop.news": "https://unstop.com/competitions?searchTerm={query}",
    "unstop.com": "https://unstop.com/competitions?searchTerm={query}",
    "recruiting.cisco.com": "https://careers.cisco.com/global/en/search-results?keywords={query}",
    "cisco.com": "https://careers.cisco.com/global/en/search-results?keywords={query}",
    "naukri.com": "https://www.naukri.com/{query}-jobs",
    "internshala.com": "https://internshala.com/internships/{query}-internship",
    "indeed.com": "https://www.indeed.com/jobs?q={query}",
    "linkedin.com": "https://www.linkedin.com/jobs/search/?keywords={query}",
    "glassdoor.com": "https://www.glassdoor.com/Job/{query}-jobs.htm",
    "amazon.com": "https://amazon.jobs/en/search?base_query={query}",
    "microsoft.com": "https://careers.microsoft.com/global/en/search?q={query}",
    "google.com": "https://careers.google.com/jobs/results/?q={query}",
}


@app.post("/api/agent/resolve-apply-link")
async def resolve_apply_link(request: ResolveApplyLinkRequest):
    """
    Resolve an apply link for jobs that don't have one.
    Uses sender-domain mapping to construct likely portal URLs.
    """
    import urllib.parse

    sender_domain = request.sender_email.split("@")[-1].lower() if "@" in request.sender_email else ""

    # Find a matching portal search URL
    search_template = None
    for domain_key, template in SENDER_PORTAL_SEARCH_MAP.items():
        if domain_key in sender_domain:
            search_template = template
            break

    if not search_template:
        return {"success": False, "error": f"No portal mapping for sender domain: {sender_domain}"}

    # Build the search query from company + job title
    query_parts = []
    if request.company and request.company.lower() not in ["email", "mails", "hiring company", "unknown"]:
        query_parts.append(request.company)
    if request.job_title:
        # Clean job title for search
        import re
        clean_title = request.job_title
        noise_patterns = [
            r"^[\w\.\-]+:\s*",
            r"We'?ve got a new job for you!?\s*",
            r"Final Call:\s*",
            r"Grab .* in vouchers\s*[-–]\s*",
        ]
        for p in noise_patterns:
            clean_title = re.sub(p, "", clean_title, flags=re.IGNORECASE).strip()
        if clean_title and len(clean_title) > 3:
            query_parts.append(clean_title)

    if not query_parts:
        return {"success": False, "error": "No query terms to search for"}

    query = " ".join(query_parts)
    encoded_query = urllib.parse.quote_plus(query)
    apply_link = search_template.replace("{query}", encoded_query)

    return {
        "success": True,
        "apply_link": apply_link,
        "source": f"portal_search:{sender_domain}",
        "query_used": query,
    }
