"""
Hill Talks — Posts API Router
Create, Read, Update, Delete posts. Like, Save, Share, Report.
"""

import re
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.storage import storage
from app.models.user import User, Follow, Block
from app.models.post import (
    Post, PostImage, Comment, Like, SavedPost,
    Hashtag, PostHashtag, Mention, ModerationStatus,
)
from app.models.notification import Notification, NotificationType
from app.models.moderation import Report, ReportType
from app.schemas.post import (
    CreatePostRequest, UpdatePostRequest,
    PostResponse, PostListResponse, PostAuthorResponse, PostImageResponse,
)
from app.schemas.user import ReportRequest

router = APIRouter(prefix="/posts", tags=["Posts"])


def _parse_hashtags(content: str) -> list[str]:
    """Extract hashtags from post content."""
    return list(set(re.findall(r"#(\w+)", content)))


def _parse_mentions(content: str) -> list[str]:
    """Extract @mentions from post content."""
    return list(set(re.findall(r"@(\w+)", content)))


async def _build_post_response(
    post: Post,
    current_user_id: uuid.UUID,
    db: AsyncSession,
) -> PostResponse:
    """Build a PostResponse with engagement counts and author info."""
    # Author info
    author = post.author
    author_profile = author.profile if hasattr(author, "profile") and author.profile else None
    author_data = PostAuthorResponse(
        id=author.id,
        username=author.username,
        display_name=author_profile.display_name if author_profile else None,
        avatar_url=author_profile.avatar_url if author_profile else None,
    )

    # Images
    images = [
        PostImageResponse(id=img.id, image_url=img.image_url, order=img.order)
        for img in (post.images or [])
    ]

    # Hashtags
    hashtags = []
    for assoc in (post.hashtag_associations or []):
        if assoc.hashtag:
            hashtags.append(assoc.hashtag.name)

    # Counts
    likes_count = (await db.execute(
        select(func.count()).select_from(Like).where(Like.post_id == post.id)
    )).scalar() or 0

    comments_count = (await db.execute(
        select(func.count()).select_from(Comment).where(Comment.post_id == post.id)
    )).scalar() or 0

    # Current user interactions
    is_liked = (await db.execute(
        select(Like).where(Like.user_id == current_user_id, Like.post_id == post.id)
    )).scalar_one_or_none() is not None

    is_saved = (await db.execute(
        select(SavedPost).where(SavedPost.user_id == current_user_id, SavedPost.post_id == post.id)
    )).scalar_one_or_none() is not None

    return PostResponse(
        id=post.id,
        author=author_data,
        content=post.content,
        images=images,
        hashtags=hashtags,
        is_published=post.is_published,
        moderation_status=post.moderation_status.value,
        likes_count=likes_count,
        comments_count=comments_count,
        share_count=post.share_count,
        is_liked=is_liked,
        is_saved=is_saved,
        original_post_id=post.original_post_id,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


@router.post("/", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    content: str = Form(...),
    images: list[UploadFile] = File(default=[]),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new post with optional images."""
    if len(content) > 5000:
        raise HTTPException(status_code=400, detail="Post content too long (max 5000 chars)")

    if len(images) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 images per post")

    # ---- AI Content Moderation ----
    import httpx
    import os
    from app.models.moderation import ModerationLog, ModerationAction

    AI_SERVICE_URL = os.environ.get("AI_SERVICE_URL", "http://ai-service:8001")
    mod_data = None

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            mod_resp = await client.post(
                f"{AI_SERVICE_URL}/api/moderate",
                json={"text": content},
            )
            if mod_resp.status_code == 200:
                mod_data = mod_resp.json()

                if not mod_data.get("is_safe", True):
                    flagged = mod_data.get("flagged_categories", [])
                    raise HTTPException(
                        status_code=422,
                        detail=f"Your post was flagged for: {', '.join(flagged)}. "
                               f"Please remove inappropriate content and try again.",
                    )
    except httpx.HTTPError:
        # AI service unavailable — allow post but proceed
        pass
    except HTTPException:
        raise  # Re-raise our own 422

    post = Post(
        author_id=current_user.id,
        content=content,
        moderation_status=ModerationStatus.APPROVED,
        is_published=True,
    )
    db.add(post)
    await db.flush()

    # Log moderation if AI scan succeeded
    if mod_data:
        mod_log = ModerationLog(
            post_id=post.id,
            action=ModerationAction.AUTO_APPROVED,
            text_score=mod_data.get("text_score", 0.0),
            image_score=mod_data.get("image_score", 0.0),
            flagged_categories=mod_data.get("flagged_categories", []),
            details=mod_data.get("details", {}),
        )
        db.add(mod_log)

    # Upload images
    allowed_types = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    for i, image in enumerate(images):
        if image.content_type not in allowed_types:
            continue
        img_data = await image.read()
        if len(img_data) > 10 * 1024 * 1024:  # 10MB max per image
            continue
        key = storage.upload_file(
            file_data=img_data,
            filename=image.filename or f"post_image_{i}.jpg",
            folder=f"posts/{post.id}",
            content_type=image.content_type,
        )
        post_image = PostImage(
            post_id=post.id,
            image_url=storage.get_file_url(key),
            order=i,
        )
        db.add(post_image)

    # Parse and save hashtags
    hashtag_names = _parse_hashtags(content)
    for tag_name in hashtag_names:
        # Get or create hashtag
        result = await db.execute(select(Hashtag).where(Hashtag.name == tag_name.lower()))
        hashtag = result.scalar_one_or_none()
        if not hashtag:
            hashtag = Hashtag(name=tag_name.lower())
            db.add(hashtag)
            await db.flush()
        hashtag.post_count += 1
        post_hashtag = PostHashtag(post_id=post.id, hashtag_id=hashtag.id)
        db.add(post_hashtag)

    # Parse and save mentions
    mentioned_usernames = _parse_mentions(content)
    for username in mentioned_usernames:
        result = await db.execute(select(User).where(User.username == username.lower()))
        mentioned_user = result.scalar_one_or_none()
        if mentioned_user and mentioned_user.id != current_user.id:
            mention = Mention(post_id=post.id, mentioned_user_id=mentioned_user.id)
            db.add(mention)
            # Notification
            notification = Notification(
                recipient_id=mentioned_user.id,
                actor_id=current_user.id,
                type=NotificationType.MENTION,
                entity_id=post.id,
                entity_type="post",
                message=f"@{current_user.username} mentioned you in a post",
            )
            db.add(notification)

    await db.flush()

    # Reload with relationships
    result = await db.execute(
        select(Post)
        .options(
            selectinload(Post.author).selectinload(User.profile),
            selectinload(Post.images),
            selectinload(Post.hashtag_associations).selectinload(PostHashtag.hashtag),
        )
        .where(Post.id == post.id)
    )
    post = result.scalar_one()

    return await _build_post_response(post, current_user.id, db)


@router.get("/", response_model=PostListResponse)
async def get_feed(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get the user's feed — posts from users they follow + their own posts.
    Sorted by newest first.
    """
    offset = (page - 1) * page_size

    # Get IDs of followed users + self
    following_result = await db.execute(
        select(Follow.following_id).where(Follow.follower_id == current_user.id)
    )
    following_ids = [row[0] for row in following_result.all()]
    following_ids.append(current_user.id)

    # Get blocked user IDs to exclude
    blocked_result = await db.execute(
        select(Block.blocked_id).where(Block.blocker_id == current_user.id)
    )
    blocked_ids = [row[0] for row in blocked_result.all()]

    # Query posts
    query = (
        select(Post)
        .options(
            selectinload(Post.author).selectinload(User.profile),
            selectinload(Post.images),
            selectinload(Post.hashtag_associations).selectinload(PostHashtag.hashtag),
        )
        .where(
            Post.author_id.in_(following_ids),
            Post.is_published == True,
            Post.moderation_status == ModerationStatus.APPROVED,
        )
        .order_by(desc(Post.created_at))
        .offset(offset)
        .limit(page_size)
    )

    if blocked_ids:
        query = query.where(Post.author_id.notin_(blocked_ids))

    result = await db.execute(query)
    posts = result.scalars().all()

    # Total count
    count_query = (
        select(func.count())
        .select_from(Post)
        .where(
            Post.author_id.in_(following_ids),
            Post.is_published == True,
            Post.moderation_status == ModerationStatus.APPROVED,
        )
    )
    if blocked_ids:
        count_query = count_query.where(Post.author_id.notin_(blocked_ids))
    total = (await db.execute(count_query)).scalar() or 0

    post_responses = []
    for post in posts:
        post_responses.append(await _build_post_response(post, current_user.id, db))

    return PostListResponse(
        posts=post_responses,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(offset + page_size) < total,
    )


@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a single post by ID."""
    result = await db.execute(
        select(Post)
        .options(
            selectinload(Post.author).selectinload(User.profile),
            selectinload(Post.images),
            selectinload(Post.hashtag_associations).selectinload(PostHashtag.hashtag),
        )
        .where(Post.id == post_id)
    )
    post = result.scalar_one_or_none()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    if not post.is_published and post.author_id != current_user.id:
        raise HTTPException(status_code=404, detail="Post not found")

    return await _build_post_response(post, current_user.id, db)


@router.put("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: uuid.UUID,
    request: UpdatePostRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Edit a post (only by author)."""
    result = await db.execute(
        select(Post)
        .options(
            selectinload(Post.author).selectinload(User.profile),
            selectinload(Post.images),
            selectinload(Post.hashtag_associations).selectinload(PostHashtag.hashtag),
        )
        .where(Post.id == post_id)
    )
    post = result.scalar_one_or_none()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to edit this post")

    post.content = request.content
    await db.flush()
    await db.refresh(post)

    return await _build_post_response(post, current_user.id, db)


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a post (by author or admin)."""
    result = await db.execute(select(Post).where(Post.id == post_id))
    post = result.scalar_one_or_none()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.author_id != current_user.id and current_user.role.value not in ("admin", "moderator"):
        raise HTTPException(status_code=403, detail="Not authorized to delete this post")

    await db.delete(post)


# ==============================
# Like / Save / Share / Report
# ==============================

@router.post("/{post_id}/like", status_code=status.HTTP_201_CREATED)
async def like_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Like a post."""
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    existing = (await db.execute(
        select(Like).where(Like.user_id == current_user.id, Like.post_id == post_id)
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Already liked this post")

    like = Like(user_id=current_user.id, post_id=post_id)
    db.add(like)

    # Notification (don't notify yourself)
    if post.author_id != current_user.id:
        notification = Notification(
            recipient_id=post.author_id,
            actor_id=current_user.id,
            type=NotificationType.LIKE,
            entity_id=post.id,
            entity_type="post",
            message=f"@{current_user.username} liked your post",
        )
        db.add(notification)

    return {"message": "Post liked"}


@router.delete("/{post_id}/like")
async def unlike_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Unlike a post."""
    like = (await db.execute(
        select(Like).where(Like.user_id == current_user.id, Like.post_id == post_id)
    )).scalar_one_or_none()
    if not like:
        raise HTTPException(status_code=404, detail="Like not found")

    await db.delete(like)
    return {"message": "Post unliked"}


@router.post("/{post_id}/save", status_code=status.HTTP_201_CREATED)
async def save_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save a post to bookmarks."""
    existing = (await db.execute(
        select(SavedPost).where(SavedPost.user_id == current_user.id, SavedPost.post_id == post_id)
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Post already saved")

    saved = SavedPost(user_id=current_user.id, post_id=post_id)
    db.add(saved)
    return {"message": "Post saved"}


@router.delete("/{post_id}/save")
async def unsave_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a post from bookmarks."""
    saved = (await db.execute(
        select(SavedPost).where(SavedPost.user_id == current_user.id, SavedPost.post_id == post_id)
    )).scalar_one_or_none()
    if not saved:
        raise HTTPException(status_code=404, detail="Saved post not found")

    await db.delete(saved)
    return {"message": "Post unsaved"}


@router.post("/{post_id}/share", status_code=status.HTTP_201_CREATED)
async def share_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Share/repost a post (creates a new post referencing the original)."""
    original = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if not original:
        raise HTTPException(status_code=404, detail="Post not found")

    # Create repost
    repost = Post(
        author_id=current_user.id,
        content=original.content,
        original_post_id=post_id,
        moderation_status=ModerationStatus.APPROVED,
        is_published=True,
    )
    db.add(repost)

    # Increment share count on original
    original.share_count += 1

    return {"message": "Post shared"}


@router.post("/{post_id}/report", status_code=status.HTTP_201_CREATED)
async def report_post(
    post_id: uuid.UUID,
    request: ReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report a post for violating community guidelines."""
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    report = Report(
        reporter_id=current_user.id,
        reported_type=ReportType.POST,
        reported_id=post_id,
        reason=request.reason,
        details=request.details,
    )
    db.add(report)

    return {"message": "Report submitted"}
