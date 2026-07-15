"""
Hill Talks — Admin API Router
User management, report review, moderation logs.
Requires admin or moderator role.
"""

import uuid
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, update
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import require_role
from app.models.user import User, UserRole
from app.models.post import Post, ModerationStatus
from app.models.moderation import Report, ModerationLog, ReportStatus

router = APIRouter(prefix="/admin", tags=["Admin"])


# ---- Response Schemas ----

class AdminUserResponse(BaseModel):
    id: uuid.UUID
    email: str
    username: str
    role: str
    is_active: bool
    is_verified: bool
    is_email_verified: bool
    created_at: datetime
    last_login: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AdminUserListResponse(BaseModel):
    users: List[AdminUserResponse]
    total: int
    page: int
    page_size: int


class UpdateUserRoleRequest(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None


class ReportResponse(BaseModel):
    id: uuid.UUID
    reporter_id: Optional[uuid.UUID] = None
    reporter_username: Optional[str] = None
    reported_type: str
    reported_id: uuid.UUID
    reason: str
    details: Optional[str] = None
    status: str
    reviewed_by: Optional[uuid.UUID] = None
    resolution_note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ResolveReportRequest(BaseModel):
    status: str  # "resolved" or "dismissed"
    resolution_note: Optional[str] = None


class ModerationLogResponse(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    action: str
    text_score: Optional[float] = None
    image_score: Optional[float] = None
    details: Optional[dict] = None
    flagged_categories: Optional[list] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DashboardStatsResponse(BaseModel):
    total_users: int
    active_users: int
    total_posts: int
    total_reports: int
    pending_reports: int
    moderation_actions: int


# ---- Endpoints ----

@router.get("/stats", response_model=DashboardStatsResponse)
async def get_dashboard_stats(
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Get admin dashboard statistics."""
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar() or 0
    active_users = (await db.execute(
        select(func.count()).select_from(User).where(User.is_active == True)
    )).scalar() or 0
    total_posts = (await db.execute(select(func.count()).select_from(Post))).scalar() or 0
    total_reports = (await db.execute(select(func.count()).select_from(Report))).scalar() or 0
    pending_reports = (await db.execute(
        select(func.count()).select_from(Report).where(Report.status == ReportStatus.PENDING)
    )).scalar() or 0
    moderation_actions = (await db.execute(
        select(func.count()).select_from(ModerationLog)
    )).scalar() or 0

    return DashboardStatsResponse(
        total_users=total_users,
        active_users=active_users,
        total_posts=total_posts,
        total_reports=total_reports,
        pending_reports=pending_reports,
        moderation_actions=moderation_actions,
    )


@router.get("/users", response_model=AdminUserListResponse)
async def list_all_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    role: Optional[str] = None,
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """List all users (admin only)."""
    offset = (page - 1) * page_size

    query = select(User)

    if search:
        query = query.where(User.username.ilike(f"%{search}%") | User.email.ilike(f"%{search}%"))
    if role:
        query = query.where(User.role == UserRole(role))

    total = (await db.execute(
        select(func.count()).select_from(query.subquery())
    )).scalar() or 0

    result = await db.execute(
        query.order_by(desc(User.created_at)).offset(offset).limit(page_size)
    )
    users = result.scalars().all()

    return AdminUserListResponse(
        users=[
            AdminUserResponse(
                id=u.id, email=u.email, username=u.username,
                role=u.role.value, is_active=u.is_active,
                is_verified=u.is_verified, is_email_verified=u.is_email_verified,
                created_at=u.created_at, last_login=u.last_login,
            )
            for u in users
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put("/users/{user_id}", response_model=AdminUserResponse)
async def update_user(
    user_id: uuid.UUID,
    request: UpdateUserRoleRequest,
    admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Update a user's role, active status, or verification (admin only)."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if request.role is not None:
        user.role = UserRole(request.role)
    if request.is_active is not None:
        user.is_active = request.is_active
    if request.is_verified is not None:
        user.is_verified = request.is_verified

    return AdminUserResponse(
        id=user.id, email=user.email, username=user.username,
        role=user.role.value, is_active=user.is_active,
        is_verified=user.is_verified, is_email_verified=user.is_email_verified,
        created_at=user.created_at, last_login=user.last_login,
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Delete a user account (admin only)."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")

    await db.delete(user)


@router.get("/reports")
async def list_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    report_status: Optional[str] = None,
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """List all reports."""
    offset = (page - 1) * page_size
    query = select(Report)

    if report_status:
        query = query.where(Report.status == ReportStatus(report_status))

    result = await db.execute(
        query.order_by(desc(Report.created_at)).offset(offset).limit(page_size)
    )
    reports = result.scalars().all()

    total = (await db.execute(
        select(func.count()).select_from(Report)
    )).scalar() or 0

    responses = []
    for r in reports:
        reporter_username = None
        if r.reporter_id:
            reporter = (await db.execute(select(User).where(User.id == r.reporter_id))).scalar_one_or_none()
            reporter_username = reporter.username if reporter else None

        responses.append(ReportResponse(
            id=r.id,
            reporter_id=r.reporter_id,
            reporter_username=reporter_username,
            reported_type=r.reported_type.value,
            reported_id=r.reported_id,
            reason=r.reason,
            details=r.details,
            status=r.status.value,
            reviewed_by=r.reviewed_by,
            resolution_note=r.resolution_note,
            created_at=r.created_at,
        ))

    return {"reports": responses, "total": total, "page": page, "page_size": page_size}


@router.put("/reports/{report_id}")
async def resolve_report(
    report_id: uuid.UUID,
    request: ResolveReportRequest,
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Resolve or dismiss a report."""
    report = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    report.status = ReportStatus(request.status)
    report.resolution_note = request.resolution_note
    report.reviewed_by = admin.id
    from datetime import datetime, timezone
    report.reviewed_at = datetime.now(timezone.utc)

    return {"message": "Report resolved"}


@router.get("/moderation-logs")
async def list_moderation_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """List moderation action logs."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(ModerationLog)
        .order_by(desc(ModerationLog.created_at))
        .offset(offset)
        .limit(page_size)
    )
    logs = result.scalars().all()

    total = (await db.execute(select(func.count()).select_from(ModerationLog))).scalar() or 0

    return {
        "logs": [
            ModerationLogResponse(
                id=l.id, post_id=l.post_id, action=l.action.value,
                text_score=l.text_score, image_score=l.image_score,
                details=l.details, flagged_categories=l.flagged_categories,
                created_at=l.created_at,
            )
            for l in logs
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_remove_post(
    post_id: uuid.UUID,
    admin: User = Depends(require_role("admin", "moderator")),
    db: AsyncSession = Depends(get_db),
):
    """Remove a post (admin/moderator content removal)."""
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    await db.delete(post)
