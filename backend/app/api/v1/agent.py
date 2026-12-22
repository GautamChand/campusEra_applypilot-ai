"""
Hill Talks — AI Job Agent API Router
Connect email, scan inbox, review jobs, approve/reject, auto-apply.
"""

import uuid
import os
import json
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, Form, Header
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, and_, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import get_db, AsyncSessionLocal
from app.core.security import get_current_user, encrypt_secret, decrypt_secret, decode_token
from app.core.config import settings
from app.core.storage import storage
from app.models.user import User
from app.models.agent import (
    AgentConfig, AgentMode, ScannedJob, JobScanStatus,
    AgentApplication, ApplicationStatus,
)
from app.schemas.agent import (
    ConnectEmailRequest, DirectApplyUrlRequest, ScanInboxRequest, ApplyJobRequest,
    ApplyAllRequest, UpdateAgentSettingsRequest, ApproveRejectRequest,
    ScannedJobResponse, ApplicationResponse, AgentSettingsResponse,
    ScanResultResponse, AgentDashboardResponse,
)

router = APIRouter(prefix="/agent", tags=["AI Job Agent"])
logger = logging.getLogger(__name__)

AI_SERVICE_URL = os.environ.get("AI_SERVICE_URL", "http://ai-service:8001")
_scheduler_lock = asyncio.Lock()


async def _get_today_applied_count(config_id: uuid.UUID, db: AsyncSession) -> int:
    """Return number of applications sent today (UTC) for an agent config."""
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return (await db.execute(
        select(func.count())
        .select_from(AgentApplication)
        .where(
            AgentApplication.agent_config_id == config_id,
            AgentApplication.status == "sent",
            AgentApplication.applied_at >= today_start,
        )
    )).scalar() or 0


# ==============================
# Connect Email
# ==============================

def _has_mail_connection(config: Optional[AgentConfig]) -> bool:
    """True when user has connected Gmail/Outlook via OAuth or IMAP App Password."""
    if not config:
        return False
    return bool(config.encrypted_password and config.provider != "profile_only")


async def _get_or_create_agent_config(current_user: User, db: AsyncSession) -> AgentConfig:
    """Ensure every user has an AgentConfig row so Job Profile, Docs, and Sessions work without requiring email connection first."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()
    if config:
        return config
    config = AgentConfig(
        user_id=current_user.id,
        email_address=current_user.email,
        encrypted_password="",
        provider="profile_only",
        mode="smart",
        daily_limit=10,
        auto_apply_delay_minutes=240,
        is_active=True,
        autofill_profile={},
    )
    db.add(config)
    await db.flush()
    return config


async def _persist_browser_state_to_db(current_user: User, db: AsyncSession, ai_result: dict) -> None:
    """Encrypt and back up saved browser session cookies/origins into Neon DB so sessions never vanish."""
    if not isinstance(ai_result, dict):
        return
    storage_state = ai_result.pop("storage_state", None)
    if not isinstance(storage_state, dict) or not storage_state.get("cookies"):
        return
    try:
        config = await _get_or_create_agent_config(current_user, db)
        prof = dict(config.autofill_profile or {})
        prof["_encrypted_browser_state"] = encrypt_secret(json.dumps(storage_state))
        config.autofill_profile = prof
        flag_modified(config, "autofill_profile")
        await db.commit()
    except Exception as e:
        logger.warning(f"Could not back up browser state to DB: {e}")


async def _restore_browser_state_from_db(user_id: uuid.UUID, db: AsyncSession) -> bool:
    """Restore encrypted browser cookies/origins from Neon DB to AI service if disk state is missing."""
    try:
        config = (await db.execute(
            select(AgentConfig).where(AgentConfig.user_id == user_id)
        )).scalar_one_or_none()
        if not config or not isinstance(config.autofill_profile, dict):
            return False
        enc = config.autofill_profile.get("_encrypted_browser_state")
        if not enc:
            return False
        raw = decrypt_secret(enc)
        if not raw:
            return False
        state_data = json.loads(raw)
        cookies = state_data.get("cookies") or []
        origins = state_data.get("origins") or []
        if not cookies:
            return False
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/import-cookies",
                json={"user_id": str(user_id), "cookies": cookies, "origins": origins},
            )
            return bool(resp.json().get("success"))
    except Exception as e:
        logger.warning(f"Could not restore browser state from DB: {e}")
        return False


@router.post("/connect-email")
async def connect_email(
    request: ConnectEmailRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Connect Gmail or Microsoft/Outlook account with App Password for inbox scanning."""
    prov = (request.provider or "gmail").lower().strip()
    if prov in ("microsoft", "outlook"):
        prov = "outlook"
    else:
        prov = "gmail"

    # Test connection via AI service
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{AI_SERVICE_URL}/api/agent/connect",
            json={"email": request.email, "app_password": request.app_password, "provider": prov},
        )
        result = resp.json()

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Connection failed"))

    existing = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    encrypted_pw = encrypt_secret(request.app_password)

    if existing:
        existing.email_address = request.email
        existing.encrypted_password = encrypted_pw
        existing.provider = prov
        existing.is_active = True
    else:
        config = AgentConfig(
            user_id=current_user.id,
            email_address=request.email,
            encrypted_password=encrypted_pw,
            provider=prov,
            mode="smart",
            daily_limit=10,
            auto_apply_delay_minutes=240,
        )
        db.add(config)

    await db.flush()

    return {
        "success": True,
        "provider": prov,
        "message": f"Connected to {request.email} ({prov})",
        "total_emails": result.get("total_emails", 0),
    }


# ==============================
# Scan Inbox
# ==============================

async def _fetch_oauth_emails(
    config: AgentConfig,
    db: AsyncSession,
    since_days: int = 7,
    max_emails: int = 50,
) -> list[dict]:
    """Fetch recent messages via Google Gmail API or Microsoft Graph API using stored OAuth tokens."""
    import json
    import base64 as _b64

    raw_secret = decrypt_secret(config.encrypted_password)
    if not raw_secret:
        raise HTTPException(status_code=400, detail="OAuth mail token could not be read. Please sign in with Google/Microsoft again.")
    try:
        tok = json.loads(raw_secret)
    except Exception:
        raise HTTPException(status_code=400, detail="Stored mail token is invalid. Please reconnect.")

    prov = tok.get("provider") or ("google" if config.provider == "gmail_oauth" else "microsoft")
    access_token = tok.get("access_token", "")
    refresh_token = tok.get("refresh_token", "")

    async def _refresh_token(client: httpx.AsyncClient) -> str:
        nonlocal tok, access_token
        if not refresh_token:
            return access_token
        if prov == "google" and settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET:
            r = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if r.status_code == 200 and r.json().get("access_token"):
                tok["access_token"] = r.json()["access_token"]
                access_token = tok["access_token"]
                config.encrypted_password = encrypt_secret(json.dumps(tok))
                await db.flush()
        elif prov == "microsoft" and settings.MICROSOFT_CLIENT_ID and settings.MICROSOFT_CLIENT_SECRET:
            r = await client.post(
                "https://login.microsoftonline.com/common/oauth2/v2.0/token",
                data={
                    "client_id": settings.MICROSOFT_CLIENT_ID,
                    "client_secret": settings.MICROSOFT_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if r.status_code == 200 and r.json().get("access_token"):
                tok["access_token"] = r.json()["access_token"]
                if r.json().get("refresh_token"):
                    tok["refresh_token"] = r.json()["refresh_token"]
                access_token = tok["access_token"]
                config.encrypted_password = encrypt_secret(json.dumps(tok))
                await db.flush()
        return access_token

    messages_out: list[dict] = []
    async with httpx.AsyncClient(timeout=45.0) as client:
        if prov == "google":
            q = f"newer_than:{max(1, since_days)}d"
            list_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
            r = await client.get(
                list_url,
                params={"q": q, "maxResults": min(max_emails, 50)},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if r.status_code == 401:
                await _refresh_token(client)
                r = await client.get(
                    list_url,
                    params={"q": q, "maxResults": min(max_emails, 50)},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            if r.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Gmail API error ({r.status_code}). Reconnect Google or use App Password.")

            msg_refs = r.json().get("messages", [])[:max_emails]

            def _walk_gmail_parts(payload: dict) -> tuple[str, str]:
                plain, html = "", ""
                mime = payload.get("mimeType", "")
                body_data = (payload.get("body") or {}).get("data")
                if body_data:
                    pad = body_data + "=" * (-len(body_data) % 4)
                    decoded = _b64.urlsafe_b64decode(pad.encode()).decode("utf-8", errors="replace")
                    if mime == "text/html":
                        html += decoded + "\n"
                    else:
                        plain += decoded + "\n"
                for part in payload.get("parts") or []:
                    p2, h2 = _walk_gmail_parts(part)
                    plain += p2
                    html += h2
                return plain, html

            for ref in msg_refs:
                mr = await client.get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{ref['id']}",
                    params={"format": "full"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if mr.status_code != 200:
                    continue
                md = mr.json()
                headers = {h["name"].lower(): h["value"] for h in md.get("payload", {}).get("headers", [])}
                sender_raw = headers.get("from", "")
                sender_email = sender_raw.split("<")[1].split(">")[0] if "<" in sender_raw and ">" in sender_raw else sender_raw
                plain, html = _walk_gmail_parts(md.get("payload") or {})
                body = f"{plain}\n---HTML---\n{html}" if (plain and html) else (plain or html or md.get("snippet", ""))
                messages_out.append({
                    "email_id": ref["id"],
                    "subject": headers.get("subject", ""),
                    "sender_email": sender_email.strip(),
                    "received_date": headers.get("date", ""),
                    "body": body,
                })
        else:
            since_iso = (datetime.now(timezone.utc) - timedelta(days=since_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            url = "https://graph.microsoft.com/v1.0/me/messages"
            params = {
                "$top": min(max_emails, 50),
                "$filter": f"receivedDateTime ge {since_iso}",
                "$select": "id,subject,from,receivedDateTime,body",
                "$orderby": "receivedDateTime desc",
            }
            r = await client.get(url, params=params, headers={"Authorization": f"Bearer {access_token}"})
            if r.status_code == 401:
                await _refresh_token(client)
                r = await client.get(url, params=params, headers={"Authorization": f"Bearer {access_token}"})
            if r.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Outlook API error ({r.status_code}). Reconnect Microsoft or use IMAP.")
            for m in r.json().get("value", []):
                sender_email = ((m.get("from") or {}).get("emailAddress") or {}).get("address", "")
                body_content = (m.get("body") or {}).get("content", "")
                messages_out.append({
                    "email_id": m.get("id", ""),
                    "subject": m.get("subject", ""),
                    "sender_email": sender_email.strip(),
                    "received_date": m.get("receivedDateTime", ""),
                    "body": body_content,
                })
    return messages_out


async def _scan_config_inbox_internal(
    config: AgentConfig,
    db: AsyncSession,
    since_days: int = 7,
    max_emails: int = 50,
) -> tuple[int, list[ScannedJobResponse], list[ScannedJob]]:
    """Shared helper to scan Gmail/Outlook (OAuth API or IMAP), rank jobs against user's resume, and persist new jobs."""
    if not _has_mail_connection(config):
        raise HTTPException(status_code=400, detail="Mailbox not connected yet. Sign in with Google/Microsoft Mail or enter an App Password.")

    if config.provider in ("gmail_oauth", "outlook_oauth"):
        raw_msgs = await _fetch_oauth_emails(config, db, since_days=since_days, max_emails=max_emails)
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/parse-emails",
                json={"messages": raw_msgs},
            )
            scan_result = resp.json()
    else:
        plain_password = decrypt_secret(config.encrypted_password)
        if not plain_password:
            raise HTTPException(status_code=400, detail="Stored email credential could not be decrypted. Please reconnect your mailbox.")

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/scan-inbox",
                json={
                    "email": config.email_address,
                    "app_password": plain_password,
                    "provider": config.provider or "gmail",
                    "since_days": since_days,
                    "max_emails": max_emails,
                },
            )
            scan_result = resp.json()

    if not scan_result.get("success"):
        raise HTTPException(status_code=500, detail=scan_result.get("error", "Scan failed"))

    from app.models.job import Resume
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == config.user_id).order_by(desc(Resume.is_primary), desc(Resume.created_at))
    )).scalar_one_or_none()
    resume_skills = resume.extracted_skills if resume and resume.extracted_skills else []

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

    existing_keys_result = await db.execute(
        select(ScannedJob.email_subject, ScannedJob.sender_email).where(
            ScannedJob.agent_config_id == config.id
        )
    )
    existing_keys = {
        ((row[0] or "").strip().lower(), (row[1] or "").strip().lower())
        for row in existing_keys_result.all()
    }

    saved_jobs: list[ScannedJobResponse] = []
    saved_orm_jobs: list[ScannedJob] = []
    timeout_at = datetime.now(timezone.utc) + timedelta(minutes=config.auto_apply_delay_minutes)

    for job_data in jobs:
        subj = job_data.get("subject", "")
        sender = job_data.get("sender_email", "")
        dedup_key = (subj.strip().lower(), sender.strip().lower())
        if dedup_key in existing_keys:
            continue
        existing_keys.add(dedup_key)

        scanned_job = ScannedJob(
            agent_config_id=config.id,
            email_subject=subj,
            sender_email=sender,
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
        saved_orm_jobs.append(scanned_job)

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

    return scan_result.get("total_scanned", 0), saved_jobs, saved_orm_jobs


@router.post("/scan-inbox", response_model=ScanResultResponse)
async def scan_inbox(
    request: ScanInboxRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Scan connected Gmail inbox for job-related emails."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if not config:
        raise HTTPException(status_code=400, detail="Email not connected. Use /connect-email first.")

    total_scanned, saved_jobs, saved_orm_jobs = await _scan_config_inbox_internal(
        config, db, since_days=request.since_days, max_emails=request.max_emails
    )

    # Mode 1 (Total Automation / silent): kick off background auto-apply right away
    if config.mode == "silent" and config.is_active and saved_orm_jobs:
        asyncio.create_task(process_due_agent_jobs(only_config_id=config.id))

    return ScanResultResponse(
        total_scanned=total_scanned,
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
        # Apply immediately via browser/email router
        result = await _apply_to_job(job, db, custom_cover_letter=request.custom_cover_letter)
        return result
    elif request.action == "dry_run":
        # Preview form-filling via browser automation WITHOUT clicking final submit
        result = await _apply_to_job(
            job,
            db,
            custom_cover_letter=request.custom_cover_letter,
            dry_run=True,
        )
        return result
    elif request.action == "mark_applied":
        # Mode 3 (Total Control): user opened portal and completed application manually
        application = AgentApplication(
            agent_config_id=job.agent_config_id,
            scanned_job_id=job.id,
            job_title=job.job_title or job.email_subject[:250] or "Open Position",
            company=job.company or "Unknown",
            applied_to_email=(job.apply_link or job.apply_email or "manual_portal")[:255],
            cover_letter=request.custom_cover_letter or "",
            match_score=job.match_score,
            status="sent",
        )
        db.add(application)
        job.status = "applied"
        await db.flush()
        return {"success": True, "apply_method": "manual", "message": f"Marked as manually applied: {job.job_title}"}
    elif request.action == "reject":
        job.status = "rejected"
        await db.flush()
        return {"success": True, "message": f"Rejected: {job.job_title}"}
    else:
        raise HTTPException(status_code=400, detail="Action must be 'approve', 'dry_run', 'mark_applied', or 'reject'")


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
    """Get all pending, login-gated, and retryable failed scanned jobs awaiting user action."""
    result = await db.execute(
        select(ScannedJob)
        .join(AgentConfig)
        .where(
            AgentConfig.user_id == current_user.id,
            ScannedJob.status.in_(["pending", "needs_session", "failed"]),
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
    """Get application history (Job Log)."""
    offset = (page - 1) * 20
    result = await db.execute(
        select(AgentApplication)
        .join(AgentConfig)
        .options(selectinload(AgentApplication.agent_config))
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

    mode_labels = {"silent": "Total Automation", "smart": "Semi Mode", "manual": "Total Control"}

    return {
        "applications": [
            ApplicationResponse(
                id=str(a.id),
                job_title=a.job_title,
                company=a.company,
                applied_to_email=a.applied_to_email,
                apply_url=a.applied_to_email if (a.applied_to_email or "").startswith("http") else None,
                mode_used=mode_labels.get(a.agent_config.mode if a.agent_config else "", "Form Agent"),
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


@router.delete("/applications/{app_id}")
async def delete_application_log(
    app_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a single application log entry owned by the user to free DB storage."""
    cfg_ids = select(AgentConfig.id).where(AgentConfig.user_id == current_user.id)
    try:
        target_uuid = uuid.UUID(app_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid application log ID")
    res = await db.execute(
        delete(AgentApplication).where(
            AgentApplication.id == target_uuid,
            AgentApplication.agent_config_id.in_(cfg_ids),
        )
    )
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Log entry not found")
    await db.commit()
    return {"success": True, "deleted": res.rowcount}


@router.delete("/applications")
async def clear_application_logs(
    failed_only: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete failed or all application logs owned by the user to save storage."""
    cfg_ids = select(AgentConfig.id).where(AgentConfig.user_id == current_user.id)
    stmt = delete(AgentApplication).where(AgentApplication.agent_config_id.in_(cfg_ids))
    if failed_only:
        stmt = stmt.where(AgentApplication.status != ApplicationStatus.SENT.value)
    res = await db.execute(stmt)
    await db.commit()
    return {"success": True, "deleted": res.rowcount or 0}


# ==============================
# Agent Settings
# ==============================

@router.get("/settings")
async def get_agent_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get agent configuration (auto-provisions profile workspace even before email connect)."""
    config = await _get_or_create_agent_config(current_user, db)
    mail_connected = _has_mail_connection(config)

    # Counts
    total_scanned = (await db.execute(
        select(func.count()).select_from(ScannedJob).where(ScannedJob.agent_config_id == config.id)
    )).scalar() or 0

    total_applied = (await db.execute(
        select(func.count()).select_from(AgentApplication).where(AgentApplication.agent_config_id == config.id)
    )).scalar() or 0

    today_applied = await _get_today_applied_count(config.id, db)
    delay_mins = config.auto_apply_delay_minutes or 240

    from app.models.user import Profile
    from app.models.job import Resume
    profile = (await db.execute(select(Profile).where(Profile.user_id == current_user.id))).scalar_one_or_none()
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == current_user.id).order_by(desc(Resume.is_primary), desc(Resume.created_at))
    )).scalar_one_or_none()
    hydrated_profile = _build_hydrated_autofill_profile(current_user, profile, resume, config)

    return {
        "connected": mail_connected,
        "mail_connected": mail_connected,
        "settings": AgentSettingsResponse(
            email=config.email_address,
            provider=config.provider,
            mail_connected=mail_connected,
            mode=config.mode,
            daily_limit=config.daily_limit,
            auto_apply_delay_minutes=delay_mins,
            auto_apply_delay_hours=round(delay_mins / 60.0, 2),
            is_active=config.is_active,
            filter_keywords=config.filter_keywords or [],
            autofill_profile=hydrated_profile,
            total_scanned=total_scanned,
            total_applied=total_applied,
            today_applied=today_applied,
        ),
    }


@router.put("/settings")
async def update_agent_settings(
    request: UpdateAgentSettingsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update agent configuration (Mode 1: silent, Mode 2: smart, Mode 3: manual)."""
    config = await _get_or_create_agent_config(current_user, db)

    valid_modes = {"silent", "smart", "manual"}
    if request.mode is not None:
        mode_lower = request.mode.lower().strip()
        if mode_lower not in valid_modes:
            raise HTTPException(
                status_code=400,
                detail="Mode must be 'silent' (Total Automation), 'smart' (Semi Mode), or 'manual' (Total Control)",
            )
        config.mode = mode_lower

    if request.daily_limit is not None:
        config.daily_limit = max(1, min(request.daily_limit, 50))

    if request.auto_apply_delay_hours is not None:
        mins = int(round(request.auto_apply_delay_hours * 60))
        config.auto_apply_delay_minutes = max(1, min(mins, 4320))  # 1 min to 72 hours
    elif request.auto_apply_delay_minutes is not None:
        config.auto_apply_delay_minutes = max(1, min(request.auto_apply_delay_minutes, 4320))

    if request.is_active is not None:
        config.is_active = request.is_active
    if request.filter_keywords is not None:
        config.filter_keywords = request.filter_keywords
    if request.autofill_profile is not None:
        existing_ap = dict(config.autofill_profile or {})
        existing_ap.update(request.autofill_profile)
        config.autofill_profile = existing_ap

    # Synchronize pending jobs' ask_expires_at with the selected mode
    pending_jobs = (await db.execute(
        select(ScannedJob).where(
            ScannedJob.agent_config_id == config.id,
            ScannedJob.status == "pending",
        )
    )).scalars().all()

    now = datetime.now(timezone.utc)
    if config.mode == "manual":
        # Total Control: clear all auto-apply timers
        for j in pending_jobs:
            j.ask_expires_at = None
    elif config.mode == "smart":
        # Semi Mode: set/refresh wait deadline from now
        new_expiry = now + timedelta(minutes=config.auto_apply_delay_minutes)
        for j in pending_jobs:
            if j.ask_expires_at is None or request.auto_apply_delay_hours is not None or request.auto_apply_delay_minutes is not None or request.mode == "smart":
                j.ask_expires_at = new_expiry
    elif config.mode == "silent":
        # Total Automation: clear wait timer and trigger background processing
        for j in pending_jobs:
            j.ask_expires_at = None

    await db.flush()

    if config.mode == "silent" and config.is_active and pending_jobs:
        asyncio.create_task(process_due_agent_jobs(only_config_id=config.id))

    return {
        "success": True,
        "message": "Settings updated",
        "mode": config.mode,
        "auto_apply_delay_minutes": config.auto_apply_delay_minutes,
        "auto_apply_delay_hours": round(config.auto_apply_delay_minutes / 60.0, 2),
    }


@router.delete("/disconnect")
async def disconnect_email(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Disconnect mailbox credentials while preserving Job Profile and Documents."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if config:
        config.encrypted_password = ""
        config.provider = "profile_only"
        await db.flush()

    return {"success": True, "message": "Mailbox disconnected. Your Job Profile and Documents are preserved."}


# ==============================
# Job Profile & Document Vault (Marksheets, Govt ID, Resume Sync)
# ==============================

def _public_profile_view(profile_dict: dict) -> dict:
    """Strip sensitive raw encrypted blobs before returning Job Profile to client."""
    out = dict(profile_dict or {})
    out.pop("govt_id_encrypted", None)
    out.pop("_encrypted_browser_state", None)
    return out


@router.get("/profile")
async def get_job_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get complete Job Profile + Document Vault (works independently of mailbox connection)."""
    config = await _get_or_create_agent_config(current_user, db)
    from app.models.user import Profile
    from app.models.job import Resume
    profile = (await db.execute(select(Profile).where(Profile.user_id == current_user.id))).scalar_one_or_none()
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == current_user.id).order_by(desc(Resume.is_primary), desc(Resume.created_at))
    )).scalar_one_or_none()
    hydrated = _build_hydrated_autofill_profile(current_user, profile, resume, config)
    return {
        "profile": _public_profile_view(hydrated),
        "documents": list((config.autofill_profile or {}).get("documents") or []),
        "has_primary_resume": resume is not None,
        "primary_resume_title": resume.title if resume else None,
    }


@router.put("/profile")
async def save_job_profile(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save Job Profile fields (personal, academics, 10th/12th marks, Govt ID, links)."""
    config = await _get_or_create_agent_config(current_user, db)
    existing_ap = dict(config.autofill_profile or {})

    # Handle Govt ID number securely (encrypt raw value, expose only masked version)
    raw_govt_id = str(payload.pop("govt_id_number", "") or "").strip()
    if raw_govt_id and not raw_govt_id.startswith("XXXX"):
        existing_ap["govt_id_encrypted"] = encrypt_secret(raw_govt_id)
        tail = raw_govt_id[-4:] if len(raw_govt_id) > 4 else raw_govt_id
        existing_ap["govt_id_masked"] = f"XXXX-XXXX-{tail}"

    # Prevent overwriting documents array or encrypted session state directly via profile form
    payload.pop("documents", None)
    payload.pop("govt_id_encrypted", None)
    payload.pop("_encrypted_browser_state", None)

    for k, v in payload.items():
        if v is not None:
            existing_ap[k] = v

    config.autofill_profile = existing_ap

    # Sync basic display fields back to Profile table
    from app.models.user import Profile
    prof = (await db.execute(select(Profile).where(Profile.user_id == current_user.id))).scalar_one_or_none()
    if not prof:
        prof = Profile(user_id=current_user.id)
        db.add(prof)
    full_name = " ".join(p for p in [existing_ap.get("first_name", ""), existing_ap.get("last_name", "")] if p).strip()
    if full_name:
        prof.display_name = full_name[:100]
    if existing_ap.get("phone"):
        prof.phone = str(existing_ap["phone"])[:20]
    if existing_ap.get("major"):
        prof.department = str(existing_ap["major"])[:200]
    if existing_ap.get("graduation_year"):
        prof.year = str(existing_ap["graduation_year"])[:20]
    if existing_ap.get("city") or existing_ap.get("location"):
        prof.location = str(existing_ap.get("location") or existing_ap.get("city"))[:100]
    if existing_ap.get("website") or existing_ap.get("portfolio"):
        prof.website = str(existing_ap.get("website") or existing_ap.get("portfolio"))[:255]

    await db.flush()
    return {
        "success": True,
        "profile": _public_profile_view(existing_ap),
        "documents": list(existing_ap.get("documents") or []),
    }


@router.post("/profile/sync-from-resume")
async def sync_profile_from_resume(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Auto-fill Job Profile fields from the user's primary/latest parsed resume."""
    config = await _get_or_create_agent_config(current_user, db)
    from app.models.user import Profile
    from app.models.job import Resume

    resume = (await db.execute(
        select(Resume).where(Resume.user_id == current_user.id).order_by(desc(Resume.is_primary), desc(Resume.created_at))
    )).scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Please upload or build a resume first.")

    profile = (await db.execute(select(Profile).where(Profile.user_id == current_user.id))).scalar_one_or_none()
    hydrated = _build_hydrated_autofill_profile(current_user, profile, resume, config)
    if resume.extracted_skills:
        hydrated["skills"] = resume.extracted_skills
    existing_ap = dict(config.autofill_profile or {})
    hydrated["documents"] = existing_ap.get("documents") or []
    if existing_ap.get("govt_id_encrypted"):
        hydrated["govt_id_encrypted"] = existing_ap["govt_id_encrypted"]
    if existing_ap.get("govt_id_masked"):
        hydrated["govt_id_masked"] = existing_ap["govt_id_masked"]
    config.autofill_profile = hydrated
    await db.flush()

    return {
        "success": True,
        "message": f"Synced fields from '{resume.title}'",
        "profile": _public_profile_view(hydrated),
    }


@router.get("/documents")
async def list_vault_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List uploaded marksheets, Govt IDs, and extra documents for job forms."""
    config = await _get_or_create_agent_config(current_user, db)
    docs = list((config.autofill_profile or {}).get("documents") or [])
    return {"documents": docs}


@router.post("/documents")
async def upload_vault_document(
    file: UploadFile = File(...),
    doc_type: str = Form("marksheet_degree"),
    label: str = Form(""),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a marksheet (10th, 12th, Degree) or Govt ID (Aadhaar/PAN/Passport) for form filling."""
    allowed_types = {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/webp",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Upload PDF, PNG, JPG, WEBP, or DOCX files only.")

    file_bytes = await file.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Document must be under 10MB.")

    file_key = storage.upload_file(
        file_data=file_bytes,
        filename=file.filename or "document.pdf",
        folder=f"documents/{current_user.id}",
        content_type=file.content_type or "application/octet-stream",
    )
    clean_key = file_key[len("local:"):] if file_key.startswith("local:") else file_key
    doc_url = f"/api/v1/agent/documents/blob/{clean_key}"

    config = await _get_or_create_agent_config(current_user, db)
    existing_ap = dict(config.autofill_profile or {})
    docs = list(existing_ap.get("documents") or [])
    doc_entry = {
        "id": str(uuid.uuid4()),
        "doc_type": doc_type.strip().lower(),
        "label": (label or file.filename or doc_type).strip()[:120],
        "filename": (file.filename or "document")[:120],
        "storage_key": file_key,
        "file_url": doc_url,
        "content_type": file.content_type or "application/octet-stream",
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    docs.append(doc_entry)
    existing_ap["documents"] = docs
    config.autofill_profile = existing_ap
    await db.flush()

    return {"success": True, "document": doc_entry, "documents": docs}


@router.get("/documents/blob/{blob_path:path}")
async def get_vault_document_blob(
    blob_path: str,
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Serve private marksheet/Govt ID document strictly to its owner or admin."""
    clean_path = blob_path.lstrip("/")
    if ".." in clean_path:
        raise HTTPException(status_code=400, detail="Invalid file path")

    raw_token = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    payload = decode_token(raw_token)
    if payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")

    requester = (await db.execute(select(User).where(User.id == payload["sub"]))).scalar_one_or_none()
    if not requester or not requester.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    req_role = requester.role.value if hasattr(requester.role, "value") else requester.role
    if req_role != "admin" and not clean_path.startswith(f"documents/{requester.id}/"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this document")

    data = storage.read_file(f"local:{clean_path}") or storage.read_file(clean_path)
    if data is None:
        raise HTTPException(status_code=404, detail="Document not found")

    ext = clean_path.lower().rsplit(".", 1)[-1] if "." in clean_path else ""
    media_map = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
    }
    return Response(content=data, media_type=media_map.get(ext, "application/octet-stream"))


@router.delete("/documents/{doc_id}")
async def delete_vault_document(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a marksheet/Govt ID document from the user's vault."""
    config = await _get_or_create_agent_config(current_user, db)
    existing_ap = dict(config.autofill_profile or {})
    docs = list(existing_ap.get("documents") or [])
    remaining = []
    removed = None
    for d in docs:
        if d.get("id") == doc_id:
            removed = d
        else:
            remaining.append(d)
    if not removed:
        raise HTTPException(status_code=404, detail="Document not found")

    if removed.get("storage_key"):
        storage.delete_file(removed["storage_key"])
    existing_ap["documents"] = remaining
    config.autofill_profile = existing_ap
    await db.flush()
    return {"success": True, "documents": remaining}


@router.post("/apply-url")
async def direct_apply_job_url(
    request: DirectApplyUrlRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fill or dry-run ANY job form URL directly using Greenhouse/Lever/Workday or AI HTML/CSS Form Extractor."""
    url = (request.job_url or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(status_code=400, detail="Enter a valid https:// job application URL")

    config = await _get_or_create_agent_config(current_user, db)
    temp_job = ScannedJob(
        agent_config_id=config.id,
        email_subject=request.job_title or f"Direct Job URL ({url[:60]})",
        sender_email="",
        job_title=request.job_title or "Direct Application",
        company=request.company or "External Company",
        apply_link=url,
        apply_email="",
        match_score=1.0,
        status="pending",
    )
    db.add(temp_job)
    await db.flush()
    await db.refresh(temp_job, ["agent_config"])

    result = await _apply_to_job(
        temp_job,
        db,
        custom_cover_letter=request.custom_cover_letter,
        dry_run=request.dry_run,
        raise_on_error=not request.dry_run,
    )
    if request.dry_run:
        await db.delete(temp_job)
        await db.flush()
    return result


# ==============================
# Browser Automation Endpoints
# ==============================

@router.post("/setup-browser")
async def setup_browser(
    current_user: User = Depends(get_current_user),
):
    """Launch headed browser inside Docker with VNC streaming via noVNC (per-user isolated)."""
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/setup-browser",
                json={"headed": True, "user_id": str(current_user.id)},
            )
            result = resp.json()
            if result.get("success") and "vnc_url" not in result:
                result["vnc_url"] = "/vnc/vnc.html?autoconnect=true&resize=scale&reconnect=true&path=websockify"
            return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/save-sessions")
async def save_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save browser sessions for the current user."""
    ai_result = None
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/save-sessions",
                json={"user_id": str(current_user.id)},
            )
            ai_result = resp.json()
    except Exception as e:
        ai_result = {"success": False, "error": str(e)}

    if ai_result and ai_result.get("success"):
        await _persist_browser_state_to_db(current_user, db, ai_result)
        return {"success": True, "message": "Sessions saved successfully!", **ai_result}

    # Secondary: local Windows host launcher sync (dev convenience only)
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
    db: AsyncSession = Depends(get_db),
):
    """Authenticate Google/LinkedIn/Microsoft headlessly and save per-user persistent cookies."""
    try:
        payload = {**request, "user_id": str(current_user.id)}
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/authenticate-portal",
                json=payload,
            )
            data = resp.json()
            await _persist_browser_state_to_db(current_user, db, data)
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/interactive-session/start")
async def interactive_session_start(
    request: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Start an in-page interactive portal sign-in session (no downloads or VNC)."""
    try:
        payload = {**request, "user_id": str(current_user.id)}
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(f"{AI_SERVICE_URL}/api/agent/interactive-session/start", json=payload)
            data = resp.json()
            await _persist_browser_state_to_db(current_user, db, data)
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/interactive-session/action")
async def interactive_session_action(
    request: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send click, keyboard, or refresh interaction to the interactive portal sign-in tab."""
    try:
        payload = {**request, "user_id": str(current_user.id)}
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(f"{AI_SERVICE_URL}/api/agent/interactive-session/action", json=payload)
            data = resp.json()
            await _persist_browser_state_to_db(current_user, db, data)
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/interactive-session/finish")
async def interactive_session_finish(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save accumulated cookies from the interactive sign-in tab and close it."""
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/interactive-session/finish",
                json={"user_id": str(current_user.id)},
            )
            data = resp.json()
            await _persist_browser_state_to_db(current_user, db, data)
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import-cookies")
async def import_cookies(
    request: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Directly import domain-scoped session cookies from user's Chrome Session Bridge."""
    try:
        config = await _get_or_create_agent_config(current_user, db)
        custom_domains = list(request.get("custom_domains") or (config.autofill_profile or {}).get("custom_domains") or [])
        payload = {**request, "user_id": str(current_user.id), "custom_domains": custom_domains}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/import-cookies",
                json=payload,
            )
            data = resp.json()
            await _persist_browser_state_to_db(current_user, db, data)
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/browser-status")
async def browser_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Check per-user browser session status and logged-in portals (auto-restoring from Neon DB if needed)."""
    try:
        config = await _get_or_create_agent_config(current_user, db)
        custom_domains = list((config.autofill_profile or {}).get("custom_domains") or [])
        cd_param = ",".join(str(d).strip() for d in custom_domains if str(d).strip())
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{AI_SERVICE_URL}/api/agent/browser-status",
                params={"user_id": str(current_user.id), "custom_domains": cd_param},
            )
            data = resp.json()
            if data.get("cookie_count", 0) == 0:
                if await _restore_browser_state_from_db(current_user.id, db):
                    resp2 = await client.get(
                        f"{AI_SERVICE_URL}/api/agent/browser-status",
                        params={"user_id": str(current_user.id), "custom_domains": cd_param},
                    )
                    data = resp2.json()
            data["custom_domains"] = custom_domains
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/validate-session")
async def validate_session(
    request: Optional[dict] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Verify saved sessions against cookie expiry & live portal status (restoring from Neon DB if needed)."""
    try:
        config = await _get_or_create_agent_config(current_user, db)
        custom_domains = list((config.autofill_profile or {}).get("custom_domains") or [])
        async with httpx.AsyncClient(timeout=18.0) as client:
            st = await client.get(
                f"{AI_SERVICE_URL}/api/agent/browser-status",
                params={"user_id": str(current_user.id)},
            )
            if st.json().get("cookie_count", 0) == 0:
                await _restore_browser_state_from_db(current_user.id, db)
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/agent/validate-session",
                json={
                    "user_id": str(current_user.id),
                    "portal": (request or {}).get("portal"),
                    "custom_domains": custom_domains,
                },
            )
            data = resp.json()
            data["custom_domains"] = custom_domains
            return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/custom-portals")
async def save_custom_portals(
    request: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save user-configured custom portal domains for session bridge & status checks."""
    raw = request.get("custom_domains") or []
    cleaned = []
    for item in raw:
        s = str(item or "").strip().lower().replace("https://", "").replace("http://", "").split("/")[0]
        if s and s not in cleaned:
            cleaned.append(s)
    config = await _get_or_create_agent_config(current_user, db)
    prof = dict(config.autofill_profile or {})
    prof["custom_domains"] = cleaned
    config.autofill_profile = prof
    flag_modified(config, "autofill_profile")
    await db.commit()
    return {"success": True, "custom_domains": cleaned}


@router.get("/progress")
async def agent_progress(
    current_user: User = Depends(get_current_user),
):
    """Get live progress step while browser form automation is running."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{AI_SERVICE_URL}/api/agent/progress",
                params={"user_id": str(current_user.id)},
            )
            return resp.json()
    except Exception:
        return {"active": False, "stage": "", "step": "Idle", "detail": ""}


@router.post("/run-auto")
async def trigger_auto_apply_run(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger an auto-apply pass for due Semi Mode or Total Automation jobs."""
    config = (await db.execute(
        select(AgentConfig).where(AgentConfig.user_id == current_user.id)
    )).scalar_one_or_none()

    if not config:
        raise HTTPException(status_code=400, detail="Email not connected")
    if config.mode == "manual":
        return {"success": False, "applied": 0, "message": "Total Control mode is active — agent never auto-applies."}

    processed = await process_due_agent_jobs(only_config_id=config.id)
    return {"success": True, "processed": processed}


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
    db: Optional[AsyncSession] = None,
) -> Optional[str]:
    """
    Try to find an apply link for a job that doesn't have one.
    Checks live DynamicConfig portal rules first (zero-redeploy hotfix),
    then falls back to AI service sender->portal mapping.
    """
    # 1. Dynamic runtime portal mapping (editable live in Admin without redeploy)
    if db is not None:
        try:
            import urllib.parse
            from app.api.v1.feedback import get_runtime_config_dict
            cfg = await get_runtime_config_dict(db)
            extra_map = cfg.get("extra_portal_search_map") or {}
            sender = (job.sender_email or job.apply_email or "").lower()
            sender_domain = sender.split("@")[-1] if "@" in sender else ""
            for domain_key, template in extra_map.items():
                if domain_key.lower() in sender_domain and template:
                    q = " ".join(p for p in [job.company or "", job.job_title or ""] if p).strip()
                    if q:
                        return template.replace("{query}", urllib.parse.quote_plus(q))
        except Exception:
            pass

    # 2. Static AI service sender->portal mapping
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


def _build_hydrated_autofill_profile(user, profile, resume, config: AgentConfig) -> dict:
    """
    Combine User, Profile, parsed Resume text/metadata, and saved AgentConfig.autofill_profile
    so every user starts with accurate form-filling defaults without manual re-entry.
    """
    import re

    saved = dict(getattr(config, "autofill_profile", None) or {})
    saved.pop("_encrypted_browser_state", None)
    saved.pop("govt_id_encrypted", None)
    parsed_text = (resume.parsed_text if resume and resume.parsed_text else "") or ""

    # Derive name
    display_name = ""
    if profile and profile.display_name:
        display_name = profile.display_name
    elif user and user.username:
        display_name = user.username.replace("_", " ").replace(".", " ").title()
    parts = display_name.split(" ", 1) if display_name else ["Applicant", ""]
    first_name = saved.get("first_name") or parts[0]
    last_name = saved.get("last_name") or (parts[1] if len(parts) > 1 else "")

    # Extract LinkedIn / GitHub / phone / CGPA / grad year from resume text if missing
    linkedin_match = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_\-%]+/?|linkedin\.com/in/[A-Za-z0-9_\-%]+", parsed_text, re.I)
    github_match = re.search(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_\-]+/?|github\.com/[A-Za-z0-9_\-]+", parsed_text, re.I)
    phone_match = re.search(r"(?:\+91[\s\-]?)?[6-9]\d{9}|\+\d{1,3}[\s\-]?\d{8,12}", parsed_text)
    cgpa_match = re.search(r"(?:cgpa|gpa)[:\s\-]*(\d(?:\.\d{1,2})?)", parsed_text, re.I)

    def _norm_url(u: Optional[str]) -> str:
        if not u:
            return ""
        return u if u.startswith("http") else f"https://{u}"

    ext_edu = (resume.extracted_education if resume and resume.extracted_education else []) or []
    ext_exp = (resume.extracted_experience if resume and resume.extracted_experience else []) or []
    first_edu = ext_edu[0] if ext_edu and isinstance(ext_edu[0], dict) else {}
    first_exp = ext_exp[0] if ext_exp and isinstance(ext_exp[0], dict) else {}

    location = (saved.get("location") or (profile.location if profile else "") or "").strip()
    city = saved.get("city") or (location.split(",")[0].strip() if location else "")
    state = saved.get("state") or (location.split(",")[1].strip() if "," in location else "")

    university_default = first_edu.get("institution") or (
        f"Graphic Era Hill University ({profile.campus})" if profile and profile.campus else ""
    )
    raw_parsed_deg = first_edu.get("degree") or ""
    if raw_parsed_deg in ("B.COM", "BA", "MA", "ME") and re.search(r"\b(?:b\.?tech|bachelor of technology)\b", parsed_text, re.I):
        raw_parsed_deg = "B.Tech"
    degree_default = raw_parsed_deg or (
        " ".join(p for p in [profile.department if profile else "", profile.year if profile else ""] if p)
        or "B.Tech"
    )

    return {
        "first_name": first_name,
        "last_name": last_name,
        "phone": saved.get("phone") or (profile.phone if profile else "") or (phone_match.group(0).strip() if phone_match else ""),
        "linkedin": saved.get("linkedin") or _norm_url(linkedin_match.group(0) if linkedin_match else ""),
        "github": saved.get("github") or _norm_url(github_match.group(0) if github_match else ""),
        "website": saved.get("website") or (profile.website if profile else "") or "",
        "address": saved.get("address") or location,
        "city": city,
        "state": state,
        "postal_code": saved.get("postal_code") or "",
        "country": saved.get("country") or "India",
        "location": location,
        "university": saved.get("university") or university_default,
        "degree": saved.get("degree") or degree_default,
        "major": saved.get("major") or (profile.department if profile else "") or "Computer Science",
        "graduation_year": saved.get("graduation_year") or "",
        "cgpa": saved.get("cgpa") or (cgpa_match.group(1) if cgpa_match else ""),
        "tenth_percentage": saved.get("tenth_percentage") or "",
        "twelfth_percentage": saved.get("twelfth_percentage") or "",
        "dob": saved.get("dob") or "",
        "govt_id_type": saved.get("govt_id_type") or "",
        "govt_id_masked": saved.get("govt_id_masked") or "",
        "summary": saved.get("summary") or (profile.bio if profile else "") or "",
        "skills": saved.get("skills") or (resume.extracted_skills if resume and resume.extracted_skills else []),
        "current_company": saved.get("current_company") or first_exp.get("company") or "",
        "current_title": saved.get("current_title") or first_exp.get("title") or "",
        "experience_years": saved.get("experience_years") or ("0" if not ext_exp else str(len(ext_exp))),
        "salary_expectation": saved.get("salary_expectation") or "Negotiable",
        "notice_period": saved.get("notice_period") or "Immediate",
        "start_date": saved.get("start_date") or "Immediately",
        "work_authorization": saved.get("work_authorization") or "Yes",
        "require_sponsorship": saved.get("require_sponsorship") or "No",
        "willing_to_relocate": saved.get("willing_to_relocate") or "Yes",
        "gender": saved.get("gender") or "Prefer not to say",
        "documents": saved.get("documents") or [],
    }


async def _apply_to_job(
    job: ScannedJob,
    db: AsyncSession,
    custom_cover_letter: Optional[str] = None,
    success_status: str = "applied",
    raise_on_error: bool = True,
    dry_run: bool = False,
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
    plain_password = decrypt_secret(config.encrypted_password) if config.encrypted_password else ""
    if plain_password.startswith("{"):
        plain_password = ""  # OAuth JSON token, not an IMAP/portal password

    # ---- Get user's real profile + hydrated autofill details ----
    from app.models.user import User, Profile
    user = (await db.execute(
        select(User).where(User.id == config.user_id)
    )).scalar_one_or_none()
    profile = (await db.execute(
        select(Profile).where(Profile.user_id == config.user_id)
    )).scalar_one_or_none()

    user_name = "Applicant"
    user_campus = profile.campus or "" if profile else ""
    user_education = "B.Tech"
    if user:
        if profile:
            if profile.display_name:
                user_name = profile.display_name
            elif user.username:
                user_name = user.username.replace("_", " ").replace(".", " ").title()
            if profile.department or profile.year:
                user_education = " ".join(p for p in [profile.department, profile.year] if p)
        elif user.username:
            user_name = user.username.replace("_", " ").replace(".", " ").title()

    # ---- Get user's resume for attachment ----
    from app.models.job import Resume
    resume = (await db.execute(
        select(Resume).where(Resume.user_id == config.user_id).order_by(desc(Resume.is_primary), desc(Resume.created_at))
    )).scalar_one_or_none()

    resume_base64 = None
    resume_filename = "resume.pdf"
    if resume and resume.file_url:
        try:
            if resume.file_url.startswith("/api/v1/resumes/blob/"):
                from app.core.storage import storage
                blob_key = resume.file_url[len("/api/v1/resumes/blob/"):]
                raw = storage.read_file(f"local:{blob_key}")
                if raw:
                    resume_base64 = base64.b64encode(raw).decode("utf-8")
                    resume_filename = blob_key.split("/")[-1]
            else:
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
    if dry_run and not custom_cover_letter:
        cover_letter = f"Dry run preview cover letter for {clean_title} at {job.company or 'your company'}."
    elif not custom_cover_letter:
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

    # ---- Hydrate full autofill dictionary for form-filling ----
    autofill = _build_hydrated_autofill_profile(user, profile, resume, config)
    first_name = autofill["first_name"]
    last_name = autofill["last_name"]

    # Determine the apply URL (existing or resolved)
    apply_url = job.apply_link

    # --- Step 1: If no apply_link, try resolving one ---
    if not apply_url:
        resolved_url = await _try_resolve_apply_link(job, AI_SERVICE_URL, db=db)
        if resolved_url:
            apply_url = resolved_url
            # Also save it back to the job for future use
            job.apply_link = resolved_url

    # --- Step 2: Browser Apply (primary method) ---
    if apply_url:
        apply_method = "browser"
        try:
            browser_payload = {
                "user_id": str(config.user_id),
                "job_url": apply_url,
                "first_name": first_name,
                "last_name": last_name,
                "email": config.email_address,
                "phone": autofill["phone"],
                "linkedin": autofill["linkedin"],
                "github": autofill["github"],
                "website": autofill["website"],
                "location": autofill["location"],
                "address": autofill["address"],
                "city": autofill["city"],
                "state": autofill["state"],
                "postal_code": autofill["postal_code"],
                "country": autofill["country"],
                "education": autofill["degree"] or user_education,
                "university": autofill["university"],
                "degree": autofill["degree"],
                "major": autofill["major"],
                "graduation_year": autofill["graduation_year"],
                "cgpa": autofill["cgpa"],
                "tenth_percentage": autofill.get("tenth_percentage", ""),
                "twelfth_percentage": autofill.get("twelfth_percentage", ""),
                "dob": autofill.get("dob", ""),
                "govt_id_type": autofill.get("govt_id_type", ""),
                "govt_id_number": decrypt_secret((config.autofill_profile or {}).get("govt_id_encrypted", "")),
                "summary": autofill.get("summary", ""),
                "current_company": autofill["current_company"],
                "current_title": autofill["current_title"],
                "experience_years": autofill["experience_years"],
                "skills": user_skills or job.matching_skills or [],
                "salary_expectation": autofill["salary_expectation"],
                "notice_period": autofill["notice_period"],
                "start_date": autofill["start_date"],
                "work_authorization": autofill["work_authorization"],
                "require_sponsorship": autofill["require_sponsorship"],
                "willing_to_relocate": autofill["willing_to_relocate"],
                "gender": autofill["gender"],
                "cover_letter": cover_letter,
                "company": job.company or "",
                "job_title": clean_title,
                "dry_run": dry_run,
                "sender_email": config.email_address,
                "sender_password": plain_password,
            }
            if resume_base64:
                browser_payload["resume_base64"] = resume_base64
                browser_payload["resume_filename"] = resume_filename

            # Restore saved cookies from Neon DB if container disk state was wiped/empty
            if isinstance(config.autofill_profile, dict) and config.autofill_profile.get("_encrypted_browser_state"):
                try:
                    async with httpx.AsyncClient(timeout=4.0) as st_client:
                        st_resp = await st_client.get(
                            f"{AI_SERVICE_URL}/api/agent/browser-status",
                            params={"user_id": str(config.user_id)},
                        )
                        if st_resp.json().get("cookie_count", 0) == 0:
                            await _restore_browser_state_from_db(config.user_id, db)
                except Exception:
                    pass

            # Release DB connection before long-running Playwright automation so pool never exhausts
            await db.commit()

            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(
                    f"{AI_SERVICE_URL}/api/agent/browser-apply",
                    json=browser_payload,
                )
                send_result = resp.json()
        except Exception as e:
            send_result = {"success": False, "status": "error", "error": f"Browser apply failed: {e}"}

    if dry_run:
        return {
            "success": bool(send_result.get("success")),
            "dry_run": True,
            "apply_method": apply_method,
            "engine": send_result.get("engine", apply_method),
            "status": send_result.get("status", "error"),
            "fields_filled": send_result.get("fields_filled", 0),
            "filled_fields": send_result.get("filled_fields", []),
            "missing_required": send_result.get("missing_required", []),
            "extracted_form_schema": send_result.get("extracted_form_schema", []),
            "resume_uploaded": send_result.get("resume_uploaded", False),
            "apply_url": send_result.get("final_url") or apply_url or "",
            "message": send_result.get("message") or send_result.get("error") or "Dry run complete",
        }

    # --- Step 3: Form-Only Policy (Companies use noreply addresses; never spam HR emails) ---
    if not apply_url:
        send_result = {
            "success": False,
            "error": "No application form link found in email. Paste the portal URL directly in 'Direct URL Apply' to fill it.",
        }

    # ---- Record application in Job Log with clear failure stage & cause ----
    target_dest = (apply_url or job.apply_link or job.apply_email or "")[:255]
    raw_status = send_result.get("status", "failed")
    stage_map = {
        "login_required": "Stage 3/5 · Session Cookies Required",
        "timeout": "Stage 2/5 · Portal Load Timeout",
        "no_form_found": "Stage 3/5 · No Form / Apply Button Found",
        "no_form_fields": "Stage 4/5 · Form Fields Unrecognized",
        "validation_error": "Stage 4/5 · Incomplete Profile / Required Fields",
        "no_submit": "Stage 5/5 · Submit Button Not Found",
        "captcha": "Stage 5/5 · CAPTCHA Verification Required",
        "expired": "Stage 3/5 · Job Posting Closed",
        "error": "Stage 2/5 · Browser Navigation Error",
    }
    raw_reason = (
        send_result.get("error")
        or send_result.get("message")
        or (f"Status: {raw_status}" if raw_status else "Application could not be submitted")
    )
    missing_req = send_result.get("missing_required") or []
    extras = []
    if missing_req:
        extras.append(f"Missing fields: {', '.join(missing_req[:5])}")
    if not resume_base64:
        extras.append("No Primary Resume attached (upload/build in Resume Builder)")
    stage_prefix = stage_map.get(raw_status, f"Stage · {raw_status}")
    failure_reason = f"[{stage_prefix}] {raw_reason}" + (f" ({'; '.join(extras)})" if extras else "")

    engine_label = send_result.get("engine") or apply_method
    application = AgentApplication(
        agent_config_id=config.id,
        scanned_job_id=job.id,
        job_title=clean_title[:255],
        company=(job.company or "Unknown")[:255],
        applied_to_email=target_dest,
        cover_letter=cover_letter,
        match_score=job.match_score,
        status="sent" if send_result.get("success") else "failed",
        error_message=(
            f"Submitted via {engine_label} ({send_result.get('fields_filled', 0)} fields filled)"
            if send_result.get("success")
            else failure_reason
        ),
    )
    db.add(application)

    # Keep failed / login-gated jobs in Scanned Jobs queue so user can fix cookies/profile and retry
    if send_result.get("success"):
        job.status = success_status
    elif raw_status == "login_required":
        job.status = "needs_session"
    elif raw_status == "expired":
        job.status = "expired"
    else:
        job.status = "failed"

    await db.commit()

    if send_result.get("success"):
        fields_cnt = send_result.get("fields_filled", 0)
        eng = send_result.get("engine", apply_method)
        return {
            "success": True,
            "message": f"Applied via {apply_method} ({eng}, {fields_cnt} fields filled) for {clean_title} @ {job.company}",
            "apply_method": apply_method,
            "engine": eng,
            "fields_filled": fields_cnt,
            "filled_fields": send_result.get("filled_fields", []),
            "apply_url": send_result.get("final_url") or apply_url or "",
            "cover_letter": cover_letter,
            "resume_attached": resume_base64 is not None,
        }
    elif raise_on_error:
        return {
            "success": False,
            "status": raw_status,
            "apply_method": apply_method,
            "engine": send_result.get("engine", apply_method),
            "fields_filled": send_result.get("fields_filled", 0),
            "filled_fields": send_result.get("filled_fields", []),
            "missing_required": missing_req,
            "apply_url": send_result.get("final_url") or apply_url or "",
            "error": failure_reason,
            "message": failure_reason,
        }
    else:
        return {
            "success": False,
            "apply_method": apply_method,
            "error": send_result.get("error", "Unknown error"),
        }


# ==============================
# Background Scheduler for 3 Modes
# ==============================

async def _acquire_distributed_lock(lock_key: str, ttl_seconds: int = 300) -> Optional[str]:
    """Acquire a cross-worker Redis lock so multi-worker deployments do not double-run jobs."""
    try:
        import redis.asyncio as aioredis
        from app.core.config import settings
        token = str(uuid.uuid4())
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        try:
            ok = await client.set(lock_key, token, ex=ttl_seconds, nx=True)
            return token if ok else ""
        finally:
            await client.aclose()
    except Exception:
        # If Redis is temporarily unavailable in single-node dev, allow local asyncio lock to proceed
        return None


async def _release_distributed_lock(lock_key: str, token: Optional[str]) -> None:
    """Release a Redis distributed lock if owned by this worker."""
    if not token:
        return
    try:
        import redis.asyncio as aioredis
        from app.core.config import settings
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        try:
            current = await client.get(lock_key)
            if current == token:
                await client.delete(lock_key)
        finally:
            await client.aclose()
    except Exception:
        pass


async def process_due_agent_jobs(only_config_id: Optional[uuid.UUID] = None) -> int:
    """
    Process pending jobs according to each user's configured mode:
    - Mode 1 (silent / Total Automation): apply to pending jobs automatically (up to daily_limit)
    - Mode 2 (smart / Semi Mode): apply to pending jobs whose ask_expires_at has passed
    - Mode 3 (manual / Total Control): never auto-apply
    """
    processed_count = 0
    lock_key = f"hilltalks:scheduler:apply:{only_config_id or 'all'}"
    dist_token = await _acquire_distributed_lock(lock_key, ttl_seconds=300)
    if dist_token == "":
        return 0  # Another worker already holds the scheduler lock

    async with _scheduler_lock:
        try:
            async with AsyncSessionLocal() as db:
                # Respect dynamic runtime pause switch (auto_apply_enabled / maintenance_mode)
                from app.api.v1.feedback import get_runtime_config_dict
                runtime_cfg = await get_runtime_config_dict(db)
                if runtime_cfg.get("maintenance_mode") or not runtime_cfg.get("auto_apply_enabled", True):
                    return 0

                cfg_query = select(AgentConfig).where(
                    AgentConfig.is_active == True,
                    AgentConfig.mode.in_(["silent", "smart"]),
                )
                if only_config_id is not None:
                    cfg_query = cfg_query.where(AgentConfig.id == only_config_id)

                configs = (await db.execute(cfg_query)).scalars().all()
                now = datetime.now(timezone.utc)

                for config in configs:
                    today_count = await _get_today_applied_count(config.id, db)
                    remaining = max(0, (config.daily_limit or 10) - today_count)
                    if remaining <= 0:
                        continue

                    job_query = (
                        select(ScannedJob)
                        .options(selectinload(ScannedJob.agent_config))
                        .where(
                            ScannedJob.agent_config_id == config.id,
                            ScannedJob.status == "pending",
                        )
                        .order_by(desc(ScannedJob.match_score))
                        .limit(remaining)
                    )
                    if config.mode == "smart":
                        job_query = job_query.where(
                            ScannedJob.ask_expires_at.isnot(None),
                            ScannedJob.ask_expires_at <= now,
                        )

                    due_jobs = (await db.execute(job_query)).scalars().all()
                    for job in due_jobs:
                        try:
                            res = await _apply_to_job(
                                job, db,
                                success_status="auto_applied",
                                raise_on_error=False,
                            )
                            if res.get("success"):
                                processed_count += 1
                            await db.commit()
                        except Exception as job_err:
                            logger.warning(f"Auto-apply failed for job {job.id}: {job_err}")
                            await db.rollback()
        except Exception as e:
            logger.error(f"Agent scheduler error: {e}")
        finally:
            await _release_distributed_lock(lock_key, dist_token)

    return processed_count


async def auto_scan_active_inboxes() -> int:
    """Periodically scan inboxes for users in Mode 1 (Total Automation) or Mode 2 (Semi Mode)."""
    new_jobs_total = 0
    lock_key = "hilltalks:scheduler:autoscan"
    dist_token = await _acquire_distributed_lock(lock_key, ttl_seconds=600)
    if dist_token == "":
        return 0
    try:
        async with AsyncSessionLocal() as db:
            from app.api.v1.feedback import get_runtime_config_dict
            runtime_cfg = await get_runtime_config_dict(db)
            if runtime_cfg.get("maintenance_mode") or not runtime_cfg.get("auto_apply_enabled", True):
                return 0

            configs = (await db.execute(
                select(AgentConfig).where(
                    AgentConfig.is_active == True,
                    AgentConfig.mode.in_(["silent", "smart"]),
                    AgentConfig.provider != "profile_only",
                    AgentConfig.encrypted_password != "",
                )
            )).scalars().all()

            for config in configs:
                try:
                    _, saved, _ = await _scan_config_inbox_internal(config, db, since_days=3, max_emails=25)
                    new_jobs_total += len(saved)
                    await db.commit()
                except Exception as scan_err:
                    logger.warning(f"Auto-scan skipped for config {config.id}: {scan_err}")
                    await db.rollback()
    except Exception as e:
        logger.error(f"Auto-scan error: {e}")
    finally:
        await _release_distributed_lock(lock_key, dist_token)
    return new_jobs_total


async def agent_scheduler_loop(interval_seconds: int = 60):
    """Background loop checking Semi Mode timeouts, Total Automation queues, and periodic inbox scans."""
    from app.core.config import settings
    await asyncio.sleep(10)  # Let services finish booting
    elapsed_since_scan = 0
    scan_every_seconds = max(300, (settings.AGENT_AUTO_SCAN_INTERVAL_MINUTES or 30) * 60)

    while True:
        try:
            if elapsed_since_scan >= scan_every_seconds:
                await auto_scan_active_inboxes()
                elapsed_since_scan = 0
            await process_due_agent_jobs()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Scheduler loop error: {e}")
        await asyncio.sleep(interval_seconds)
        elapsed_since_scan += interval_seconds

