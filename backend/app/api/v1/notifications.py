"""
Hill Talks — Notifications API Router
"""

import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, update
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.notification import Notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationResponse(BaseModel):
    id: uuid.UUID
    actor_id: Optional[uuid.UUID] = None
    actor_username: Optional[str] = None
    actor_avatar: Optional[str] = None
    type: str
    entity_id: Optional[uuid.UUID] = None
    entity_type: Optional[str] = None
    message: Optional[str] = None
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationListResponse(BaseModel):
    notifications: List[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int


@router.get("/", response_model=NotificationListResponse)
async def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List the current user's notifications."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(Notification)
        .where(Notification.recipient_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .offset(offset)
        .limit(page_size)
    )
    notifications = result.scalars().all()

    total = (await db.execute(
        select(func.count()).select_from(Notification)
        .where(Notification.recipient_id == current_user.id)
    )).scalar() or 0

    unread_count = (await db.execute(
        select(func.count()).select_from(Notification)
        .where(Notification.recipient_id == current_user.id, Notification.is_read == False)
    )).scalar() or 0

    responses = []
    for n in notifications:
        actor_username = None
        actor_avatar = None
        if n.actor_id:
            actor = (await db.execute(select(User).where(User.id == n.actor_id))).scalar_one_or_none()
            if actor:
                await db.refresh(actor, ["profile"])
                actor_username = actor.username
                actor_avatar = actor.profile.avatar_url if actor.profile else None

        responses.append(NotificationResponse(
            id=n.id,
            actor_id=n.actor_id,
            actor_username=actor_username,
            actor_avatar=actor_avatar,
            type=n.type.value,
            entity_id=n.entity_id,
            entity_type=n.entity_type,
            message=n.message,
            is_read=n.is_read,
            created_at=n.created_at,
        ))

    return NotificationListResponse(
        notifications=responses,
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
    )


@router.put("/{notification_id}/read")
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark a single notification as read."""
    n = (await db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_id == current_user.id,
        )
    )).scalar_one_or_none()

    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")

    n.is_read = True
    return {"message": "Notification marked as read"}


@router.put("/read-all")
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark all notifications as read for the current user."""
    await db.execute(
        update(Notification)
        .where(
            Notification.recipient_id == current_user.id,
            Notification.is_read == False,
        )
        .values(is_read=True)
    )
    return {"message": "All notifications marked as read"}
