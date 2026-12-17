"""
Hill Talks — AI Job Agent API Router
Connect email, scan inbox, review jobs, approve/reject, auto-apply.
"""

import uuid
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.agent import (
    AgentConfig, AgentMode, ScannedJob, JobScanStatus,
    AgentApplication, ApplicationStatus,
)
from app.schemas.agent import (
    ConnectEmailRequest, ScanInboxRequest, ApplyJobRequest,
    ApplyAllRequest, UpdateAgentSettingsRequest, ApproveRejectRequest,
    ScannedJobResponse, ApplicationResponse, AgentSettingsResponse,
    ScanResultResponse, AgentDashboardResponse,
)

router = APIRouter(prefix="/agent", tags=["AI Job Agent"])

AI_SERVICE_URL = os.environ.get("AI_SERVICE_URL", "http://ai-service:8001")


# ==============================
# Connect Email
# ==============================

@router.post("/connect-email")
async def connect_email(
    request: ConnectEmailRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Connect Gmail account with App Password. Tests connection first."""
    # Test connection via AI service
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{AI_SERVICE_URL}/api/agent/connect",
            json={"email": request.email, "app_password": request.app_password},
        )
        result = resp.json()

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Connection failed"))

    # Save or update config
    existing = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if existing:
        existing.email_address = request.email
        existing.encrypted_password = request.app_password  # TODO: encrypt in production
        existing.is_active = True
    else:
        config = AgentConfig(
            user_id=current_user.id,
            email_address=request.email,
            encrypted_password=request.app_password,
            provider="gmail",
            mode="smart",
            daily_limit=10,
            auto_apply_delay_minutes=10,
        )
        db.add(config)

    await db.flush()

    return {
        "success": True,
        "message": f"Connected to {request.email}",
        "total_emails": result.get("total_emails", 0),
    }


# ==============================
# Scan Inbox
# ==============================

@router.post("/scan-inbox", response_model=ScanResultResponse)
async def scan_inbox(
    request: ScanInboxRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Scan connected Gmail inbox for job-related emails."""
    # Get agent config
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if not config:
        raise HTTPException(status_code=400, detail="Email not connected. Use /connect-email first.")

    # Scan via AI service
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{AI_SERVICE_URL}/api/agent/scan-inbox",
            json={
                "email": config.email_address,
                "app_password": config.encrypted_password,
                "since_days": request.since_days,
                "max_emails": request.max_emails,
            },
        )
        scan_result = resp.json()

    if not scan_result.get("success"):
        raise HTTPException(status_code=500, detail=scan_result.get("error", "Scan failed"))

    # Get user's resume skills for matching
    from app.models.job import Resume
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == current_user.id).order_by(desc(Resume.created_at))
    )).scalar_one_or_none()

    resume_skills = resume.extracted_skills if resume and resume.extracted_skills else []

    # Match & rank jobs
    jobs = scan_result.get("jobs", [])
    if jobs and resume_skills:
        async with httpx.AsyncClient(timeout=15.0) as client:
            rank_resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/match-rank",
                json={"jobs": jobs, "resume_skills": resume_skills},
            )
            rank_result = rank_resp.json()
            if rank_result.get("success"):
                jobs = rank_result["ranked_jobs"]

    # Save scanned jobs to database
    saved_jobs = []
    timeout_at = datetime.now(timezone.utc) + timedelta(minutes=config.auto_apply_delay_minutes)

    for job_data in jobs:
        scanned_job = ScannedJob(
            agent_config_id=config.id,
            email_subject=job_data.get("subject", ""),
            sender_email=job_data.get("sender_email", ""),
            job_title=job_data.get("job_title", ""),
            company=job_data.get("company", ""),
            requirements=job_data.get("requirements", []),
            skills=job_data.get("skills", []),
            deadline=job_data.get("deadline"),
            days_until_deadline=job_data.get("days_until_deadline"),
            apply_email=job_data.get("apply_email", ""),
            apply_link=job_data.get("apply_link"),
            job_type=job_data.get("job_type", ""),
            location=job_data.get("location"),
            stipend=job_data.get("stipend"),
            match_score=job_data.get("match_score", 0.0),
            skill_score=job_data.get("skill_score", 0.0),
            deadline_score=job_data.get("deadline_score", 0.0),
            matching_skills=job_data.get("matching_skills", []),
            status="pending",
            ask_expires_at=timeout_at if config.mode == "smart" else None,
        )
        db.add(scanned_job)
        await db.flush()

        saved_jobs.append(ScannedJobResponse(
            id=str(scanned_job.id),
            email_subject=scanned_job.email_subject,
            sender_email=scanned_job.sender_email,
            job_title=scanned_job.job_title,
            company=scanned_job.company,
            skills=scanned_job.skills or [],
            deadline=scanned_job.deadline,
            days_until_deadline=scanned_job.days_until_deadline,
            apply_email=scanned_job.apply_email,
            apply_link=scanned_job.apply_link,
            job_type=scanned_job.job_type,
            location=scanned_job.location,
            stipend=scanned_job.stipend,
            match_score=scanned_job.match_score,
            skill_score=scanned_job.skill_score,
            deadline_score=scanned_job.deadline_score,
            matching_skills=scanned_job.matching_skills or [],
            status=scanned_job.status,
            ask_expires_at=scanned_job.ask_expires_at.isoformat() if scanned_job.ask_expires_at else None,
            scanned_at=scanned_job.scanned_at.isoformat() if scanned_job.scanned_at else None,
        ))

    return ScanResultResponse(
        total_scanned=scan_result.get("total_scanned", 0),
        job_emails_found=len(saved_jobs),
        jobs=saved_jobs,
    )


# ==============================
# Approve / Reject Job
# ==============================

@router.post("/jobs/{job_id}/action")
async def approve_or_reject_job(
    job_id: uuid.UUID,
    request: ApproveRejectRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Approve or reject a scanned job for auto-apply."""
    from sqlalchemy.orm import selectinload
    job = (await db.execute(
        select(ScannedJob)
        .join(AgentConfig)
        .options(selectinload(ScannedJob.agent_config))
        .where(ScannedJob.id == job_id, AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if request.action == "approve":
        # Apply immediately
        result = await _apply_to_job(job, db)
        return result
    elif request.action == "reject":
        job.status = "rejected"
        await db.flush()
        return {"success": True, "message": f"Rejected: {job.job_title}"}
    else:
        raise HTTPException(status_code=400, detail="Action must be 'approve' or 'reject'")


# ==============================
# Apply to Specific Job
# ==============================

@router.post("/apply")
async def apply_to_job_endpoint(
    request: ApplyJobRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Apply to a specific scanned job."""
    from sqlalchemy.orm import selectinload
    job = (await db.execute(
        select(ScannedJob)
        .join(AgentConfig)
        .options(selectinload(ScannedJob.agent_config))
        .where(
            ScannedJob.id == uuid.UUID(request.scanned_job_id),
            AgentConfig.user_id == current_user.id,
        )
    )).scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return await _apply_to_job(job, db, custom_cover_letter=request.custom_cover_letter)


# ==============================
# Get Pending Jobs
# ==============================

@router.get("/pending-jobs")
async def get_pending_jobs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all pending scanned jobs awaiting user action."""
    result = await db.execute(
        select(ScannedJob)
        .join(AgentConfig)
        .where(
            AgentConfig.user_id == current_user.id,
            ScannedJob.status == "pending",
        )
        .order_by(desc(ScannedJob.match_score))
    )
    jobs = result.scalars().all()

    return {
        "jobs": [
            ScannedJobResponse(
                id=str(j.id),
                email_subject=j.email_subject,
                sender_email=j.sender_email,
                job_title=j.job_title,
                company=j.company,
                skills=j.skills or [],
                deadline=j.deadline,
                days_until_deadline=j.days_until_deadline,
                apply_email=j.apply_email,
                apply_link=j.apply_link,
                job_type=j.job_type,
                location=j.location,
                stipend=j.stipend,
                match_score=j.match_score,
                skill_score=j.skill_score,
                deadline_score=j.deadline_score,
                matching_skills=j.matching_skills or [],
                status=j.status,
                ask_expires_at=j.ask_expires_at.isoformat() if j.ask_expires_at else None,
                scanned_at=j.scanned_at.isoformat() if j.scanned_at else None,
            )
            for j in jobs
        ],
        "total": len(jobs),
    }


# ==============================
# Application History
# ==============================

@router.get("/applications")
async def get_applications(
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get application history."""
    offset = (page - 1) * 20
    result = await db.execute(
        select(AgentApplication)
        .join(AgentConfig)
        .where(AgentConfig.user_id == current_user.id)
        .order_by(desc(AgentApplication.applied_at))
        .offset(offset)
        .limit(20)
    )
    apps = result.scalars().all()

    count = (await db.execute(
        select(func.count())
        .select_from(AgentApplication)
        .join(AgentConfig)
        .where(AgentConfig.user_id == current_user.id)
    )).scalar() or 0

    return {
        "applications": [
            ApplicationResponse(
                id=str(a.id),
                job_title=a.job_title,
                company=a.company,
                applied_to_email=a.applied_to_email,
                match_score=a.match_score,
                status=a.status,
                cover_letter=a.cover_letter,
                error_message=a.error_message,
                applied_at=a.applied_at.isoformat() if a.applied_at else None,
            )
            for a in apps
        ],
        "total": count,
        "page": page,
    }


# ==============================
# Agent Settings
# ==============================

@router.get("/settings")
async def get_agent_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get agent configuration."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if not config:
        return {"connected": False}

    # Counts
    total_scanned = (await db.execute(
        select(func.count()).select_from(ScannedJob).where(ScannedJob.agent_config_id == config.id)
    )).scalar() or 0

    total_applied = (await db.execute(
        select(func.count()).select_from(AgentApplication).where(AgentApplication.agent_config_id == config.id)
    )).scalar() or 0

    return {
        "connected": True,
        "settings": AgentSettingsResponse(
            email=config.email_address,
            provider=config.provider,
            mode=config.mode,
            daily_limit=config.daily_limit,
            auto_apply_delay_minutes=config.auto_apply_delay_minutes,
            is_active=config.is_active,
            filter_keywords=config.filter_keywords or [],
            total_scanned=total_scanned,
            total_applied=total_applied,
        ),
    }


@router.put("/settings")
async def update_agent_settings(
    request: UpdateAgentSettingsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update agent configuration."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if not config:
        raise HTTPException(status_code=400, detail="Email not connected")

    if request.mode:
        config.mode = request.mode
    if request.daily_limit is not None:
        config.daily_limit = max(1, min(request.daily_limit, 50))
    if request.auto_apply_delay_minutes is not None:
        config.auto_apply_delay_minutes = max(1, min(request.auto_apply_delay_minutes, 60))
    if request.is_active is not None:
        config.is_active = request.is_active
    if request.filter_keywords is not None:
        config.filter_keywords = request.filter_keywords

    await db.flush()
    return {"success": True, "message": "Settings updated"}


@router.delete("/disconnect")
async def disconnect_email(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Disconnect email and delete credentials."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if config:
        await db.delete(config)
        await db.flush()

    return {"success": True, "message": "Email disconnected and credentials deleted"}


# ==============================
# Browser Automation Endpoints
# ==============================

@router.post("/setup-browser")
async def setup_browser(
    current_user: User = Depends(get_current_user),
):
    """Launch headed browser inside Docker with VNC streaming via noVNC."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/setup-browser",
                json={"headed": True},
            )
            result = resp.json()
            # Add the noVNC URL for the frontend to connect to
            if result.get("success") and "vnc_url" not in result:
                result["vnc_url"] = "http://localhost:6080/vnc.html?autoconnect=true&resize=scale"
            return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/save-sessions")
async def save_sessions(
    current_user: User = Depends(get_current_user),
):
    """Save browser sessions from Docker AI service (or host launcher if active)."""
    # 1. Primary: Save sessions directly in AI service (for noVNC streaming browser & automated sessions)
    ai_result = None
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(f"{AI_SERVICE_URL}/api/agent/save-sessions")
            ai_result = resp.json()
    except Exception as e:
        ai_result = {"success": False, "error": str(e)}

    # If AI service saved sessions successfully, return immediately
    if ai_result and ai_result.get("success"):
        return {"success": True, "message": "Sessions saved successfully!", **ai_result}

    # 2. Secondary: If host launcher is running on local Windows, sync from it (quick 2s check)
    HOST_LAUNCHER_URL = os.environ.get("HOST_LAUNCHER_URL", "http://host.docker.internal:8002")
    sync_result = None
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.post(f"{HOST_LAUNCHER_URL}/sync-sessions")
            sync_result = resp.json()
    except Exception:
        pass

    if sync_result and sync_result.get("success"):
        return {"success": True, "message": "Sessions synced from Chrome to AI Agent!", **sync_result}
    elif ai_result and ai_result.get("error"):
        return ai_result
    else:
        return {"success": False, "error": "Could not save sessions. Make sure you logged in and the browser session is active."}



@router.post("/authenticate-portal")
async def authenticate_portal(
    request: dict,
    current_user: User = Depends(get_current_user),
):
    """Authenticate Google/LinkedIn/Microsoft headlessly and save persistent cookies."""
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/authenticate-portal",
                json=request,
            )
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import-cookies")
async def import_cookies(
    request: dict,
    current_user: User = Depends(get_current_user),
):
    """Directly import session cookies."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/import-cookies",
                json=request,
            )
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/browser-status")
async def browser_status(
    current_user: User = Depends(get_current_user),
):
    """Check browser session status and logged-in portals."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{AI_SERVICE_URL}/api/agent/browser-status")
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# Internal: Apply to a job (Router: Browser-First → Email Fallback)
# ==============================

# Addresses that should never receive application emails
NOREPLY_PATTERNS = [
    "noreply", "no-reply", "no_reply", "donotreply", "do-not-reply",
    "notifications@", "digest@", "newsletter@", "mailer@", "mailer-daemon",
    "bounce@", "postmaster@", "updates@", "news@",
]


def _is_noreply(email: str) -> bool:
    """Check if an email address is a noreply/automated address."""
    email_lower = email.lower()
    return any(p in email_lower for p in NOREPLY_PATTERNS)


async def _try_resolve_apply_link(
    job: "ScannedJob",
    ai_service_url: str,
) -> Optional[str]:
    """
    Try to find an apply link for a job that doesn't have one.
    Uses sender→portal mapping and email body analysis.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{ai_service_url}/api/agent/resolve-apply-link",
                json={
                    "sender_email": job.sender_email or job.apply_email or "",
                    "job_title": job.job_title or "",
                    "company": job.company or "",
                    "email_subject": job.email_subject or "",
                },
            )
            result = resp.json()
            if result.get("success") and result.get("apply_link"):
                return result["apply_link"]
    except Exception:
        pass
    return None


async def _apply_to_job(
    job: ScannedJob,
    db: AsyncSession,
    custom_cover_letter: Optional[str] = None,
) -> dict:
    """
    Internal helper: Generate cover letter and apply to a job.

    Apply Priority (Browser-First):
    1. Browser Apply via apply_link (if present)
    2. Resolve apply_link from AI service (if no link)
    3. Browser Apply via resolved link
    4. Email SMTP (only if no link AND valid non-noreply email)
    """
    import re
    import base64

    config = job.agent_config

    # ---- Get user's real name from profile ----
    from app.models.user import User, Profile
    user = (await db.execute(
        select(User).where(User.id == config.user_id)
    )).scalar_one_or_none()

    user_name = "Applicant"
    user_phone = ""
    user_campus = ""
    user_education = "B.Tech"
    if user:
        profile = (await db.execute(
            select(Profile).where(Profile.user_id == user.id)
        )).scalar_one_or_none()
        if profile and profile.display_name:
            user_name = profile.display_name
            user_campus = profile.campus or ""
        elif user.username:
            user_name = user.username.replace("_", " ").replace(".", " ").title()

    # ---- Get user's resume for attachment ----
    from app.models.job import Resume
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == config.user_id).order_by(desc(Resume.created_at))
    )).scalar_one_or_none()

    resume_base64 = None
    resume_filename = "resume.pdf"
    if resume and resume.file_url:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(resume.file_url)
                if resp.status_code == 200:
                    resume_base64 = base64.b64encode(resp.content).decode("utf-8")
                    if "/" in resume.file_url:
                        resume_filename = resume.file_url.split("/")[-1].split("?")[0]
        except Exception:
            pass  # Continue without attachment

    # ---- Clean job title (strip email-subject noise) ----
    clean_title = job.job_title or "the open position"
    noise_patterns = [
        r"^[\w\.\-]+:\s*",                         # "Gauti.0.007.0: "
        r"We'?ve got a new job for you!?\s*",       # Cisco pattern
        r"New jobs? (?:at|that) .+ that match.*$",  # Microsoft pattern
        r"Sign in to your .+ account.*$",           # Microsoft Learn
        r"Congrats!?\s*You'?re in\.?\s*",           # Coursera pattern
    ]
    for pattern in noise_patterns:
        clean_title = re.sub(pattern, "", clean_title, flags=re.IGNORECASE).strip()

    if not clean_title or len(clean_title) < 3:
        clean_title = f"Open Position at {job.company}" if job.company else "the open position"

    # ---- Get user's skills from resume ----
    user_skills = []
    if resume and resume.extracted_skills:
        user_skills = resume.extracted_skills

    # ---- Generate cover letter via AI service ----
    if not custom_cover_letter:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                cl_resp = await client.post(
                    f"{AI_SERVICE_URL}/api/agent/generate-cover-letter",
                    json={
                        "job_title": clean_title,
                        "company": job.company or "your company",
                        "user_name": user_name,
                        "user_email": config.email_address,
                        "user_campus": user_campus,
                        "user_education": user_education,
                        "job_skills": job.skills or [],
                        "user_skills": user_skills or job.matching_skills or [],
                    },
                )
                cl_result = cl_resp.json()
                cover_letter = cl_result.get("cover_letter", "")
        except Exception:
            cover_letter = f"I am writing to apply for the {clean_title} position at {job.company}."
    else:
        cover_letter = custom_cover_letter

    # ============================================================
    # APPLY ROUTER — Browser-First, Email Last Resort
    # ============================================================
    apply_method = "none"
    send_result = {"success": False, "error": "No apply method available"}

    name_parts = user_name.split(" ", 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    # Determine the apply URL (existing or resolved)
    apply_url = job.apply_link

    # --- Step 1: If no apply_link, try resolving one ---
    if not apply_url:
        resolved_url = await _try_resolve_apply_link(job, AI_SERVICE_URL)
        if resolved_url:
            apply_url = resolved_url
            # Also save it back to the job for future use
            job.apply_link = resolved_url

    # --- Step 2: Browser Apply (primary method) ---
    if apply_url:
        apply_method = "browser"
        try:
            browser_payload = {
                "job_url": apply_url,
                "first_name": first_name,
                "last_name": last_name,
                "email": config.email_address,
                "phone": "",
                "cover_letter": cover_letter,
                "company": job.company or "",
                "job_title": clean_title,
                "sender_email": config.email_address,
                "sender_password": config.encrypted_password,
            }
            if resume_base64:
                browser_payload["resume_base64"] = resume_base64
                browser_payload["resume_filename"] = resume_filename

            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(
                    f"{AI_SERVICE_URL}/api/agent/browser-apply",
                    json=browser_payload,
                )
                send_result = resp.json()
        except Exception as e:
            send_result = {"success": False, "error": f"Browser apply failed: {e}"}

    # --- Step 3: Email SMTP Fallback (only if browser failed AND valid email exists) ---
    has_valid_email = job.apply_email and not _is_noreply(job.apply_email)

    if not send_result.get("success") and has_valid_email:
        if apply_method == "browser":
            apply_method = "email_fallback"
        else:
            apply_method = "email"

        try:
            email_payload = {
                "sender_email": config.email_address,
                "sender_password": config.encrypted_password,
                "to_email": job.apply_email,
                "job_title": clean_title,
                "company": job.company or "Company",
                "cover_letter": cover_letter,
                "user_name": user_name,
            }
            if resume_base64:
                email_payload["resume_base64"] = resume_base64
                email_payload["resume_filename"] = resume_filename

            async with httpx.AsyncClient(timeout=30.0) as client:
                send_resp = await client.post(
                    f"{AI_SERVICE_URL}/api/agent/send-application",
                    json=email_payload,
                )
                send_result = send_resp.json()
        except Exception as e:
            send_result = {"success": False, "error": str(e)}

    # --- Step 4: No valid method available ---
    if not send_result.get("success") and apply_method == "none":
        # Both browser and email are unavailable
        error_msg = "No apply method: "
        if not apply_url:
            error_msg += "no portal link found"
        if job.apply_email and _is_noreply(job.apply_email):
            error_msg += f", email {job.apply_email} is a noreply address"
        elif not job.apply_email:
            error_msg += ", no apply email found"
        send_result = {"success": False, "error": error_msg}

    # ---- Record application ----
    application = AgentApplication(
        agent_config_id=config.id,
        scanned_job_id=job.id,
        job_title=clean_title,
        company=job.company or "Unknown",
        applied_to_email=job.apply_link or job.apply_email or "",
        cover_letter=cover_letter,
        match_score=job.match_score,
        status="sent" if send_result.get("success") else "failed",
        error_message=send_result.get("error") if not send_result.get("success") else None,
    )
    db.add(application)

    # Update job status
    job.status = "applied" if send_result.get("success") else "pending"
    await db.flush()

    if send_result.get("success"):
        return {
            "success": True,
            "message": f"Applied via {apply_method} for {clean_title} @ {job.company}",
            "apply_method": apply_method,
            "engine": send_result.get("engine", apply_method),
            "apply_url": apply_url or "",
            "cover_letter": cover_letter,
            "resume_attached": resume_base64 is not None,
        }
    else:
        raise HTTPException(
            status_code=500,
            detail=f"Failed ({apply_method}): {send_result.get('error', 'Unknown error')}",
        )

