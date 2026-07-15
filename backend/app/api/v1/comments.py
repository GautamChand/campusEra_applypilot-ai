"""
Hill Talks — Comments API Router
Threaded comments on posts.
"""

import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.post import Post, Comment
from app.models.notification import Notification, NotificationType
from app.schemas.post import (
    CreateCommentRequest, UpdateCommentRequest,
    CommentResponse, CommentListResponse, CommentAuthorResponse,
)

router = APIRouter(prefix="/posts/{post_id}/comments", tags=["Comments"])


@router.post("/", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: uuid.UUID,
    request: CreateCommentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a comment to a post."""
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    # Validate parent comment if threaded reply
    if request.parent_id:
        parent = (await db.execute(
            select(Comment).where(Comment.id == request.parent_id, Comment.post_id == post_id)
        )).scalar_one_or_none()
        if not parent:
            raise HTTPException(status_code=404, detail="Parent comment not found")

    comment = Comment(
        post_id=post_id,
        author_id=current_user.id,
        content=request.content,
        parent_id=request.parent_id,
    )
    db.add(comment)
    await db.flush()

    # Notification (don't notify yourself)
    if post.author_id != current_user.id:
        notification = Notification(
            recipient_id=post.author_id,
            actor_id=current_user.id,
            type=NotificationType.COMMENT,
            entity_id=post.id,
            entity_type="post",
            message=f"@{current_user.username} commented on your post",
        )
        db.add(notification)

    await db.refresh(current_user, ["profile"])

    return CommentResponse(
        id=comment.id,
        post_id=comment.post_id,
        author=CommentAuthorResponse(
            id=current_user.id,
            username=current_user.username,
            display_name=current_user.profile.display_name if current_user.profile else None,
            avatar_url=current_user.profile.avatar_url if current_user.profile else None,
        ),
        content=comment.content,
        parent_id=comment.parent_id,
        replies_count=0,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
    )


@router.get("/", response_model=CommentListResponse)
async def get_comments(
    post_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List comments on a post (top-level, sorted by newest first)."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(Comment)
        .where(Comment.post_id == post_id, Comment.parent_id == None)
        .order_by(desc(Comment.created_at))
        .offset(offset)
        .limit(page_size)
    )
    comments = result.scalars().all()

    total = (await db.execute(
        select(func.count()).select_from(Comment)
        .where(Comment.post_id == post_id, Comment.parent_id == None)
    )).scalar() or 0

    comment_responses = []
    for comment in comments:
        author = (await db.execute(select(User).where(User.id == comment.author_id))).scalar_one()
        await db.refresh(author, ["profile"])

        replies_count = (await db.execute(
            select(func.count()).select_from(Comment).where(Comment.parent_id == comment.id)
        )).scalar() or 0

        comment_responses.append(CommentResponse(
            id=comment.id,
            post_id=comment.post_id,
            author=CommentAuthorResponse(
                id=author.id,
                username=author.username,
                display_name=author.profile.display_name if author.profile else None,
                avatar_url=author.profile.avatar_url if author.profile else None,
            ),
            content=comment.content,
            parent_id=comment.parent_id,
            replies_count=replies_count,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
        ))

    return CommentListResponse(
        comments=comment_responses,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put("/{comment_id}", response_model=CommentResponse)
async def update_comment(
    post_id: uuid.UUID,
    comment_id: uuid.UUID,
    request: UpdateCommentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Edit a comment (only by author)."""
    comment = (await db.execute(
        select(Comment).where(Comment.id == comment_id, Comment.post_id == post_id)
    )).scalar_one_or_none()

    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to edit this comment")

    comment.content = request.content
    await db.flush()

    await db.refresh(current_user, ["profile"])

    return CommentResponse(
        id=comment.id,
        post_id=comment.post_id,
        author=CommentAuthorResponse(
            id=current_user.id,
            username=current_user.username,
            display_name=current_user.profile.display_name if current_user.profile else None,
            avatar_url=current_user.profile.avatar_url if current_user.profile else None,
        ),
        content=comment.content,
        parent_id=comment.parent_id,
        replies_count=0,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
    )


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    post_id: uuid.UUID,
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a comment (by author or admin)."""
    comment = (await db.execute(
        select(Comment).where(Comment.id == comment_id, Comment.post_id == post_id)
    )).scalar_one_or_none()

    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.author_id != current_user.id and current_user.role.value not in ("admin", "moderator"):
        raise HTTPException(status_code=403, detail="Not authorized to delete this comment")

    await db.delete(comment)
