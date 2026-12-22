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

import asyncio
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


@app.on_event("startup")
async def _prewarm_browser():
    """Pre-warm shared headless Chromium quietly in the background after startup."""
    async def _bg():
        await asyncio.sleep(5)
        try:
            await browser_agent._get_warm_browser()
        except Exception:
            pass
    asyncio.create_task(_bg())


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


class BuildImproveResumeRequest(BaseModel):
    profile: Dict = {}
    resume_text: str = ""
    current_skills: List[str] = []
    target_role: str = ""
    job_description: str = ""
    render_pdf: bool = True


@app.post("/api/build-improve-resume")
async def build_improve_resume(request: BuildImproveResumeRequest):
    """Audit resume completeness/ATS fit and generate a clean ATS-friendly PDF resume from Job Profile + parsed resume."""
    import base64
    import html as _html

    prof = request.profile or {}
    provider = get_resume_provider()
    parsed = provider.extract_skills(request.resume_text or "") if request.resume_text else {"skills": [], "education": [], "experience": []}

    combined_skills = list(dict.fromkeys(
        [str(s).strip() for s in (prof.get("skills") or []) if str(s).strip()]
        + [str(s).strip() for s in (request.current_skills or []) if str(s).strip()]
        + [str(s).strip() for s in (parsed.get("skills") or []) if str(s).strip()]
    ))

    # Optional JD analysis
    ats_detail = {}
    if request.job_description.strip():
        ats_detail = provider.analyze(
            resume_text=(request.resume_text or "") + " " + " ".join(combined_skills) + " " + str(prof.get("summary", "")),
            resume_skills=combined_skills,
            job_description=request.job_description,
            required_skills=[],
            preferred_skills=[],
            job_title=request.target_role,
        )

    # Compute ATS Readiness Breakdown (0-100)
    full_name = " ".join(p for p in [prof.get("first_name", ""), prof.get("last_name", "")] if p).strip() or "Candidate"
    score = 0
    suggestions = []
    strengths = []

    if prof.get("phone") and (prof.get("email") or prof.get("linkedin") or prof.get("github")):
        score += 20
        strengths.append("Contact info and professional profiles (LinkedIn/GitHub) are present.")
    else:
        suggestions.append("Add Phone number, LinkedIn, and GitHub URLs in your Job Profile for recruiter & ATS verification.")

    if len(combined_skills) >= 6:
        score += 25
        strengths.append(f"{len(combined_skills)} relevant technical/domain skills detected.")
    elif combined_skills:
        score += 12
        suggestions.append("Add at least 6–10 concrete technical skills (languages, frameworks, tools) to improve ATS keyword matching.")
    else:
        suggestions.append("No technical skills found yet — upload a resume or add skills in your Job Profile.")

    if prof.get("university") and (prof.get("degree") or prof.get("major")):
        score += 20
        strengths.append("Academic degree, university, and graduation details are complete.")
    else:
        suggestions.append("Fill in University, Degree, Major, and Graduation Year in Job Profile.")

    if prof.get("cgpa") or prof.get("tenth_percentage") or prof.get("twelfth_percentage"):
        score += 15
        strengths.append("Academic scores (CGPA / 10th / 12th) ready for campus & portal forms.")
    else:
        suggestions.append("Include CGPA and 10th/12th percentages — most Indian placement forms require them.")

    summary = (prof.get("summary") or "").strip()
    role_title = (request.target_role or prof.get("current_title") or "Software & Engineering Candidate").strip()
    if not summary:
        top_skills = ", ".join(combined_skills[:8]) if combined_skills else "software development and problem solving"
        summary = (
            f"Detail-oriented {role_title} pursuing {prof.get('degree') or 'B.Tech'} in {prof.get('major') or 'Computer Science'} "
            f"at {prof.get('university') or 'University'}. Skilled in {top_skills}, with a strong focus on building reliable, "
            f"production-ready systems and delivering measurable impact."
        )
        suggestions.append("We generated an ATS-ready Professional Summary for you — feel free to customize it in Job Profile.")
    else:
        score += 20
        strengths.append("Custom Professional Summary included.")

    if ats_detail.get("recommendations"):
        suggestions.extend(ats_detail["recommendations"])

    score = min(100, score + (10 if request.resume_text else 0))

    # Build crisp single-column ATS-compliant HTML
    esc = _html.escape
    contact_parts = [p for p in [
        prof.get("email", ""),
        prof.get("phone", ""),
        prof.get("location") or prof.get("city", ""),
        prof.get("linkedin", ""),
        prof.get("github", ""),
        prof.get("website", ""),
    ] if str(p).strip()]

    edu_lines = []
    if prof.get("university") or prof.get("degree"):
        edu_meta = " · ".join(str(x) for x in [
            prof.get("degree", ""),
            prof.get("major", ""),
            f"Class of {prof['graduation_year']}" if prof.get("graduation_year") else "",
            f"CGPA: {prof['cgpa']}" if prof.get("cgpa") else "",
        ] if str(x).strip())
        edu_lines.append(f"<div class='item'><strong>{esc(str(prof.get('university') or 'University'))}</strong><br/><span>{esc(edu_meta)}</span></div>")
    for e in (parsed.get("education") or [])[:3]:
        txt = str(e.get("text", "")).strip()
        if txt and txt.lower() not in (prof.get("university") or "").lower():
            edu_lines.append(f"<div class='item'><span>{esc(txt[:220])}</span></div>")
    if prof.get("twelfth_percentage") or prof.get("tenth_percentage"):
        school_scores = " | ".join(x for x in [
            f"Class XII: {prof['twelfth_percentage']}%" if prof.get("twelfth_percentage") else "",
            f"Class X: {prof['tenth_percentage']}%" if prof.get("tenth_percentage") else "",
        ] if x)
        edu_lines.append(f"<div class='item'><span>{esc(school_scores)}</span></div>")

    exp_lines = []
    if prof.get("current_company") or prof.get("current_title"):
        exp_lines.append(
            f"<div class='item'><strong>{esc(str(prof.get('current_title') or 'Role'))}</strong> — {esc(str(prof.get('current_company') or 'Organization'))}</div>"
        )
    for ex in (parsed.get("experience") or [])[:5]:
        txt = str(ex.get("text", "")).strip()
        if txt:
            exp_lines.append(f"<div class='item'>• {esc(txt[:240])}</div>")

    skills_html = ", ".join(esc(s) for s in combined_skills[:30]) or "Python, JavaScript, SQL, Git, Problem Solving"

    html_doc = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #141414; margin: 0; padding: 0; font-size: 11pt; line-height: 1.45; }}
  h1 {{ font-size: 20pt; margin: 0 0 4px 0; color: #141414; letter-spacing: -0.02em; }}
  .role {{ font-size: 11.5pt; font-weight: 600; color: #e51f52; margin-bottom: 6px; }}
  .contact {{ font-size: 9.2pt; color: #4b5563; margin-bottom: 14px; border-bottom: 1.5px solid #e5e7eb; padding-bottom: 10px; }}
  h2 {{ font-size: 10.5pt; text-transform: uppercase; letter-spacing: 0.08em; color: #111827; border-bottom: 1px solid #d1d5db; padding-bottom: 3px; margin: 14px 0 8px 0; }}
  p {{ margin: 0 0 8px 0; color: #1f2937; }}
  .item {{ margin-bottom: 6px; color: #1f2937; }}
  .skills {{ font-size: 10pt; color: #1f2937; }}
</style>
</head>
<body>
  <h1>{esc(full_name)}</h1>
  <div class="role">{esc(role_title)}</div>
  <div class="contact">{esc("  •  ".join(contact_parts))}</div>

  <h2>Professional Summary</h2>
  <p>{esc(summary)}</p>

  <h2>Technical Skills</h2>
  <div class="skills">{skills_html}</div>

  <h2>Education</h2>
  {"".join(edu_lines) or "<div class='item'>Update Education details in Job Profile.</div>"}

  <h2>Experience &amp; Projects</h2>
  {"".join(exp_lines) or "<div class='item'>• Add internships, projects, and roles to strengthen ATS impact.</div>"}
</body>
</html>"""

    pdf_base64 = None
    if request.render_pdf:
        try:
            pdf_bytes = await browser_agent.render_html_to_pdf(html_doc)
            pdf_base64 = base64.b64encode(pdf_bytes).decode("utf-8")
        except Exception as pdf_err:
            import logging
            logging.getLogger(__name__).warning(f"PDF render skipped: {pdf_err}")

    return {
        "success": True,
        "readiness_score": score,
        "jd_ats_score": round(ats_detail.get("ats_score", 0) * 100) if ats_detail else None,
        "matching_skills": ats_detail.get("matching_skills", []),
        "missing_skills": ats_detail.get("missing_skills", []),
        "strengths": strengths,
        "suggestions": suggestions[:8],
        "improved_summary": summary,
        "skills": combined_skills,
        "resume_html": html_doc,
        "pdf_base64": pdf_base64,
    }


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
    provider: str = "gmail"


class InboxScanRequest(BaseModel):
    email: str
    app_password: str
    provider: str = "gmail"
    since_days: int = 7
    max_emails: int = 50


class ParseEmailsRequest(BaseModel):
    messages: List[Dict]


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
    """Test Gmail or Outlook connection with App Password."""
    result = email_agent.connect(request.email, request.app_password, provider=request.provider)
    email_agent.disconnect()
    return result


@app.post("/api/agent/scan-inbox")
async def agent_scan_inbox(request: InboxScanRequest):
    """Scan Gmail or Outlook inbox for job-related emails."""
    result = email_agent.scan_inbox(
        email_address=request.email,
        app_password=request.app_password,
        since_days=request.since_days,
        max_emails=request.max_emails,
        provider=request.provider,
    )
    return result


@app.post("/api/agent/parse-emails")
async def agent_parse_emails(request: ParseEmailsRequest):
    """Parse pre-fetched messages from Gmail API or Microsoft Graph OAuth."""
    return email_agent.parse_raw_messages(request.messages)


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
    tenth_percentage: str = ""
    twelfth_percentage: str = ""
    dob: str = ""
    govt_id_type: str = ""
    govt_id_number: str = ""
    summary: str = ""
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
    cookies: list[dict] = []
    cookie_string: str = ""
    domain: str = ""
    origins: list[dict] = []
    source: str = "extension"
    custom_domains: list[str] = []


class ValidateSessionRequest(BaseModel):
    user_id: Optional[str] = None
    portal: Optional[str] = None
    custom_domains: list[str] = []


class InteractiveStartRequest(BaseModel):
    user_id: Optional[str] = None
    portal: str = "LinkedIn"
    url: str = ""
    email: str = ""
    password: str = ""


class InteractiveActionRequest(BaseModel):
    user_id: Optional[str] = None
    action: str = "refresh"
    x: Optional[float] = None
    y: Optional[float] = None
    text: str = ""
    key: str = ""


class InteractiveFinishRequest(BaseModel):
    user_id: Optional[str] = None


@app.post("/api/agent/interactive-session/start")
async def agent_interactive_start(request: InteractiveStartRequest):
    return await browser_agent.interactive_start(
        user_id=request.user_id,
        portal=request.portal,
        url=request.url,
        email=request.email,
        password=request.password,
    )


@app.post("/api/agent/interactive-session/action")
async def agent_interactive_action(request: InteractiveActionRequest):
    return await browser_agent.interactive_action(
        user_id=request.user_id,
        action=request.action,
        x=request.x,
        y=request.y,
        text=request.text,
        key=request.key,
    )


@app.post("/api/agent/interactive-session/finish")
async def agent_interactive_finish(request: InteractiveFinishRequest):
    return await browser_agent.interactive_finish(user_id=request.user_id)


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
    """Directly import browser session cookies (JSON array or raw cookie string)."""
    result = await browser_agent.import_cookies(
        request.cookies,
        user_id=request.user_id,
        cookie_string=request.cookie_string,
        domain=request.domain,
        origins=request.origins,
        source=request.source,
        custom_domains=request.custom_domains,
    )
    return result


@app.get("/api/agent/browser-status")
async def agent_browser_status(user_id: Optional[str] = None, custom_domains: Optional[str] = None):
    """Check browser session status and logged-in portals."""
    doms = [d.strip() for d in (custom_domains or "").split(",") if d.strip()]
    result = await browser_agent.check_session_status(user_id=user_id, custom_domains=doms)
    return result


@app.post("/api/agent/validate-session")
async def agent_validate_session(request: ValidateSessionRequest):
    """Verify saved portal sessions against expiry and live portal endpoints."""
    return await browser_agent.validate_session(
        user_id=request.user_id,
        portal=request.portal,
        custom_domains=request.custom_domains,
    )


@app.get("/api/agent/progress")
async def agent_progress(user_id: Optional[str] = None):
    """Return live execution stage of the browser form agent for a user."""
    return browser_agent.get_progress(user_id=user_id)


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
        "tenth_percentage": request.tenth_percentage,
        "twelfth_percentage": request.twelfth_percentage,
        "dob": request.dob,
        "govt_id_type": request.govt_id_type,
        "govt_id_number": request.govt_id_number,
        "summary": request.summary,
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
    "microsoft.com": "https://jobs.careers.microsoft.com/global/en/search?q={query}",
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
    from email_parser import email_parser
    for blocked in email_parser.IGNORE_SENDERS:
        if blocked in request.sender_email.lower():
            return {"success": False, "error": f"Blocked non-job sender: {request.sender_email}"}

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
