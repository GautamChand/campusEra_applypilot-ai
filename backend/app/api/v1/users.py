"""
Hill Talks — Users API Router
Profile management, Follow/Unfollow, Block/Unblock, Search, Report.
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, and_

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.storage import storage
from app.models.user import User, Profile, Follow, Block
from app.models.moderation import Report, ReportType
from app.schemas.user import (
    UserResponse, ProfileResponse, UpdateProfileRequest,
    UserSearchResponse, UserListResponse,
    FollowResponse, FollowListResponse, ReportRequest,
)

router = APIRouter(prefix="/users", tags=["Users"])


# ==============================
# Profile Endpoints
# ==============================

@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the current authenticated user's profile."""
    await db.refresh(current_user, ["profile"])

    # Count followers/following
    followers_count = (await db.execute(
        select(func.count()).select_from(Follow).where(Follow.following_id == current_user.id)
    )).scalar()
    following_count = (await db.execute(
        select(func.count()).select_from(Follow).where(Follow.follower_id == current_user.id)
    )).scalar()

    profile_data = None
    if current_user.profile:
        profile_data = ProfileResponse.model_validate(current_user.profile)

    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        role=current_user.role.value,
        is_verified=current_user.is_verified,
        is_email_verified=current_user.is_email_verified,
        profile=profile_data,
        followers_count=followers_count or 0,
        following_count=following_count or 0,
        created_at=current_user.created_at,
    )


@router.put("/me", response_model=UserResponse)
async def update_profile(
    request: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update the current user's profile."""
    await db.refresh(current_user, ["profile"])

    if not current_user.profile:
        profile = Profile(user_id=current_user.id)
        db.add(profile)
        await db.flush()
        await db.refresh(current_user, ["profile"])

    # Update only provided fields
    update_data = request.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(current_user.profile, key, value)

    await db.flush()
    await db.refresh(current_user, ["profile"])

    return await get_current_user_profile(current_user, db)


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload or update profile picture."""
    # Validate file type
    allowed_types = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{file.content_type}' not allowed. Use: {', '.join(allowed_types)}",
        )

    # Validate file size (5MB max)
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large. Maximum 5MB.")

    # Upload to S3
    key = storage.upload_file(
        file_data=content,
        filename=file.filename or "avatar.jpg",
        folder=f"avatars/{current_user.id}",
        content_type=file.content_type,
    )
    avatar_url = storage.get_file_url(key)

    # Update profile
    await db.refresh(current_user, ["profile"])
    if current_user.profile:
        current_user.profile.avatar_url = avatar_url
    else:
        profile = Profile(user_id=current_user.id, avatar_url=avatar_url)
        db.add(profile)

    return {"avatar_url": avatar_url}


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a user's public profile."""
    # Check if blocked
    blocked = await db.execute(
        select(Block).where(
            or_(
                and_(Block.blocker_id == current_user.id, Block.blocked_id == user_id),
                and_(Block.blocker_id == user_id, Block.blocked_id == current_user.id),
            )
        )
    )
    if blocked.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="User not found")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    await db.refresh(user, ["profile"])

    followers_count = (await db.execute(
        select(func.count()).select_from(Follow).where(Follow.following_id == user.id)
    )).scalar()
    following_count = (await db.execute(
        select(func.count()).select_from(Follow).where(Follow.follower_id == user.id)
    )).scalar()

    profile_data = None
    if user.profile:
        profile_data = ProfileResponse.model_validate(user.profile)

    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        role=user.role.value,
        is_verified=user.is_verified,
        is_email_verified=user.is_email_verified,
        profile=profile_data,
        followers_count=followers_count or 0,
        following_count=following_count or 0,
        created_at=user.created_at,
    )


@router.get("/search/", response_model=UserSearchResponse)
async def search_users(
    q: str = Query(..., min_length=1, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Search users by username or display name."""
    search_term = f"%{q}%"
    offset = (page - 1) * page_size

    query = (
        select(User)
        .outerjoin(Profile, User.id == Profile.user_id)
        .where(
            or_(
                User.username.ilike(search_term),
                Profile.display_name.ilike(search_term),
            )
        )
        .where(User.is_active == True)
        .offset(offset)
        .limit(page_size)
    )

    result = await db.execute(query)
    users = result.scalars().all()

    # Count total
    count_query = (
        select(func.count())
        .select_from(User)
        .outerjoin(Profile, User.id == Profile.user_id)
        .where(
            or_(
                User.username.ilike(search_term),
                Profile.display_name.ilike(search_term),
            )
        )
        .where(User.is_active == True)
    )
    total = (await db.execute(count_query)).scalar()

    user_list = []
    for user in users:
        await db.refresh(user, ["profile"])
        profile_data = None
        if user.profile:
            profile_data = ProfileResponse.model_validate(user.profile)
        user_list.append(UserListResponse(
            id=user.id,
            username=user.username,
            role=user.role.value,
            is_verified=user.is_verified,
            profile=profile_data,
        ))

    return UserSearchResponse(
        users=user_list,
        total=total or 0,
        page=page,
        page_size=page_size,
    )


# ==============================
# Follow Endpoints
# ==============================

@router.post("/{user_id}/follow", status_code=status.HTTP_201_CREATED)
async def follow_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Follow a user."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot follow yourself")

    # Check target user exists
    target = await db.execute(select(User).where(User.id == user_id))
    if not target.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="User not found")

    # Check if already following
    existing = await db.execute(
        select(Follow).where(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Already following this user")

    follow = Follow(follower_id=current_user.id, following_id=user_id)
    db.add(follow)

    # Create notification
    from app.models.notification import Notification, NotificationType
    notification = Notification(
        recipient_id=user_id,
        actor_id=current_user.id,
        type=NotificationType.FOLLOW,
        entity_id=current_user.id,
        entity_type="user",
        message=f"@{current_user.username} started following you",
    )
    db.add(notification)

    return {"message": "User followed successfully"}


@router.delete("/{user_id}/follow")
async def unfollow_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Unfollow a user."""
    result = await db.execute(
        select(Follow).where(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id,
        )
    )
    follow = result.scalar_one_or_none()
    if not follow:
        raise HTTPException(status_code=404, detail="Not following this user")

    await db.delete(follow)
    return {"message": "User unfollowed successfully"}


@router.get("/{user_id}/followers", response_model=FollowListResponse)
async def get_followers(
    user_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List a user's followers."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(Follow)
        .where(Follow.following_id == user_id)
        .offset(offset)
        .limit(page_size)
    )
    follows = result.scalars().all()

    total = (await db.execute(
        select(func.count()).select_from(Follow).where(Follow.following_id == user_id)
    )).scalar()

    users = []
    for f in follows:
        follower = await db.execute(select(User).where(User.id == f.follower_id))
        follower_user = follower.scalar_one_or_none()
        if follower_user:
            await db.refresh(follower_user, ["profile"])
            # Check if current user is following them
            is_following_result = await db.execute(
                select(Follow).where(
                    Follow.follower_id == current_user.id,
                    Follow.following_id == follower_user.id,
                )
            )
            users.append(FollowResponse(
                id=follower_user.id,
                username=follower_user.username,
                display_name=follower_user.profile.display_name if follower_user.profile else None,
                avatar_url=follower_user.profile.avatar_url if follower_user.profile else None,
                is_following=is_following_result.scalar_one_or_none() is not None,
            ))

    return FollowListResponse(
        users=users,
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{user_id}/following", response_model=FollowListResponse)
async def get_following(
    user_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List users that a user is following."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(Follow)
        .where(Follow.follower_id == user_id)
        .offset(offset)
        .limit(page_size)
    )
    follows = result.scalars().all()

    total = (await db.execute(
        select(func.count()).select_from(Follow).where(Follow.follower_id == user_id)
    )).scalar()

    users = []
    for f in follows:
        following = await db.execute(select(User).where(User.id == f.following_id))
        following_user = following.scalar_one_or_none()
        if following_user:
            await db.refresh(following_user, ["profile"])
            is_following_result = await db.execute(
                select(Follow).where(
                    Follow.follower_id == current_user.id,
                    Follow.following_id == following_user.id,
                )
            )
            users.append(FollowResponse(
                id=following_user.id,
                username=following_user.username,
                display_name=following_user.profile.display_name if following_user.profile else None,
                avatar_url=following_user.profile.avatar_url if following_user.profile else None,
                is_following=is_following_result.scalar_one_or_none() is not None,
            ))

    return FollowListResponse(
        users=users,
        total=total or 0,
        page=page,
        page_size=page_size,
    )


# ==============================
# Block / Report Endpoints
# ==============================

@router.post("/{user_id}/block", status_code=status.HTTP_201_CREATED)
async def block_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Block a user."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot block yourself")

    existing = await db.execute(
        select(Block).where(
            Block.blocker_id == current_user.id,
            Block.blocked_id == user_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="User already blocked")

    block = Block(blocker_id=current_user.id, blocked_id=user_id)
    db.add(block)

    # Also unfollow in both directions
    for follower_id, following_id in [(current_user.id, user_id), (user_id, current_user.id)]:
        follow_result = await db.execute(
            select(Follow).where(
                Follow.follower_id == follower_id,
                Follow.following_id == following_id,
            )
        )
        follow = follow_result.scalar_one_or_none()
        if follow:
            await db.delete(follow)

    return {"message": "User blocked successfully"}


@router.delete("/{user_id}/block")
async def unblock_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Unblock a user."""
    result = await db.execute(
        select(Block).where(
            Block.blocker_id == current_user.id,
            Block.blocked_id == user_id,
        )
    )
    block = result.scalar_one_or_none()
    if not block:
        raise HTTPException(status_code=404, detail="User not blocked")

    await db.delete(block)
    return {"message": "User unblocked successfully"}


@router.post("/{user_id}/report", status_code=status.HTTP_201_CREATED)
async def report_user(
    user_id: uuid.UUID,
    request: ReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report a user for violating community guidelines."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot report yourself")

    target = await db.execute(select(User).where(User.id == user_id))
    if not target.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="User not found")

    report = Report(
        reporter_id=current_user.id,
        reported_type=ReportType.USER,
        reported_id=user_id,
        reason=request.reason,
        details=request.details,
    )
    db.add(report)

    return {"message": "Report submitted successfully"}
