"""
Hill Talks / ApplyPilot AI — Feedback & Dynamic Runtime Config Router
Collects live user bug reports and serves dynamic runtime configuration.
"""

import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Header, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func

from app.core.database import get_db
from app.core.security import get_current_user, decode_token, require_role
from app.models.user import User
from app.models.feedback import UserFeedback, DynamicConfig

router = APIRouter(prefix="/feedback", tags=["Feedback & Dynamic Config"])


# ---- Schemas ----

class SubmitFeedbackRequest(BaseModel):
    category: str = Field("bug", max_length=50)
    severity: str = Field("medium", max_length=20)
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5, max_length=5000)
    page_url: Optional[str] = None
    context_json: Dict[str, Any] = Field(default_factory=dict)


class UpdateFeedbackRequest(BaseModel):
    status: str  # open, investigating, fixed, wont_fix
    admin_note: Optional[str] = None


class UpdateDynamicConfigRequest(BaseModel):
    announcement_banner: Optional[str] = None
    announcement_type: Optional[str] = "info"  # info, success, warning
    maintenance_mode: Optional[bool] = None
    auto_apply_enabled: Optional[bool] = None
    default_agent_mode: Optional[str] = None
    extra_portal_search_map: Optional[Dict[str, str]] = None


# ---- Helpers ----

async def _get_optional_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            return None
        return (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    except Exception:
        return None


DEFAULT_RUNTIME_CONFIG: Dict[str, Any] = {
    "announcement_banner": "",
    "announcement_type": "info",
    "maintenance_mode": False,
    "auto_apply_enabled": True,
    "default_agent_mode": "smart",
    "extra_portal_search_map": {},
}


async def get_runtime_config_dict(db: AsyncSession) -> Dict[str, Any]:
    rows = (await db.execute(select(DynamicConfig))).scalars().all()
    cfg = dict(DEFAULT_RUNTIME_CONFIG)
    for row in rows:
        if isinstance(row.value, dict) and "val" in row.value:
            cfg[row.key] = row.value["val"]
        else:
            cfg[row.key] = row.value
    return cfg


# ---- Public / User Endpoints ----

@router.get("/public-config")
async def get_public_runtime_config(db: AsyncSession = Depends(get_db)):
    """Public dynamic config read by the frontend on load so live announcements and flags apply immediately."""
    cfg = await get_runtime_config_dict(db)
    return {
        "announcement_banner": cfg.get("announcement_banner", ""),
        "announcement_type": cfg.get("announcement_type", "info"),
        "maintenance_mode": bool(cfg.get("maintenance_mode", False)),
        "auto_apply_enabled": bool(cfg.get("auto_apply_enabled", True)),
        "default_agent_mode": cfg.get("default_agent_mode", "smart"),
    }


@router.post("")
async def submit_feedback(
    payload: SubmitFeedbackRequest,
    request: Request,
    current_user: Optional[User] = Depends(_get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit a bug report, portal issue, or feature suggestion."""
    valid_categories = {"bug", "portal_issue", "feature", "ui", "other"}
    valid_severities = {"low", "medium", "high", "critical"}
    cat = payload.category.lower() if payload.category.lower() in valid_categories else "bug"
    sev = payload.severity.lower() if payload.severity.lower() in valid_severities else "medium"

    fb = UserFeedback(
        user_id=current_user.id if current_user else None,
        user_email=current_user.email if current_user else None,
        username=current_user.username if current_user else "guest",
        category=cat,
        severity=sev,
        title=payload.title.strip(),
        description=payload.description.strip(),
        page_url=payload.page_url,
        user_agent=request.headers.get("user-agent", "")[:500],
        context_json=payload.context_json or {},
        status="open",
    )
    db.add(fb)
    await db.flush()

    return {
        "success": True,
        "id": str(fb.id),
        "message": "Thank you! Your feedback was logged and can be tracked live under My Reports.",
    }


@router.get("/mine")
async def get_my_feedback(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List feedback submitted by the logged-in user and show live resolution status."""
    rows = (await db.execute(
        select(UserFeedback)
        .where(UserFeedback.user_id == current_user.id)
        .order_by(desc(UserFeedback.created_at))
        .limit(50)
    )).scalars().all()

    return {
        "items": [
            {
                "id": str(r.id),
                "category": r.category,
                "severity": r.severity,
                "title": r.title,
                "description": r.description,
                "status": r.status,
                "admin_note": r.admin_note,
                "page_url": r.page_url,
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ]
    }


# ---- Admin Triage & Dynamic Config Endpoints ----

@router.get("/admin/all")
async def admin_list_feedback(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Admin view of all user feedback and bug reports."""
    query = select(UserFeedback).order_by(desc(UserFeedback.created_at)).limit(200)
    if status:
        query = query.where(UserFeedback.status == status)
    if category:
        query = query.where(UserFeedback.category == category)

    rows = (await db.execute(query)).scalars().all()
    open_count = (await db.execute(
        select(func.count()).select_from(UserFeedback).where(UserFeedback.status == "open")
    )).scalar() or 0

    return {
        "open_count": open_count,
        "items": [
            {
                "id": str(r.id),
                "user_email": r.user_email,
                "username": r.username,
                "category": r.category,
                "severity": r.severity,
                "title": r.title,
                "description": r.description,
                "page_url": r.page_url,
                "user_agent": r.user_agent,
                "context_json": r.context_json or {},
                "status": r.status,
                "admin_note": r.admin_note,
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.put("/admin/{feedback_id}")
async def admin_update_feedback(
    feedback_id: uuid.UUID,
    payload: UpdateFeedbackRequest,
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Update feedback status and add a live fix/response note visible to the user."""
    valid_statuses = {"open", "investigating", "fixed", "wont_fix"}
    if payload.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(valid_statuses)}")

    fb = (await db.execute(select(UserFeedback).where(UserFeedback.id == feedback_id))).scalar_one_or_none()
    if not fb:
        raise HTTPException(status_code=404, detail="Feedback item not found")

    fb.status = payload.status
    if payload.admin_note is not None:
        fb.admin_note = payload.admin_note
    fb.resolved_by = admin.id
    fb.updated_at = datetime.now(timezone.utc)
    await db.flush()

    return {"success": True, "status": fb.status}


@router.get("/admin/config")
async def admin_get_runtime_config(
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Get full dynamic runtime configuration."""
    return await get_runtime_config_dict(db)


@router.put("/admin/config")
async def admin_update_runtime_config(
    payload: UpdateDynamicConfigRequest,
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Update dynamic runtime settings live without redeploying."""
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        existing = (await db.execute(select(DynamicConfig).where(DynamicConfig.key == k))).scalar_one_or_none()
        if existing:
            existing.value = {"val": v}
            existing.updated_at = datetime.now(timezone.utc)
        else:
            db.add(DynamicConfig(key=k, value={"val": v}))
    await db.flush()
    return {"success": True, "config": await get_runtime_config_dict(db)}
