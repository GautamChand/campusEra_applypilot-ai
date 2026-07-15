"""
Hill Talks — Post & Comment Pydantic Schemas
"""

from typing import Optional, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field


# ==============================
# Post Schemas
# ==============================

class PostImageResponse(BaseModel):
    id: UUID
    image_url: str
    order: int

    model_config = {"from_attributes": True}


class PostAuthorResponse(BaseModel):
    id: UUID
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None

    model_config = {"from_attributes": True}


class CreatePostRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class UpdatePostRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class PostResponse(BaseModel):
    id: UUID
    author: PostAuthorResponse
    content: Optional[str] = None
    images: List[PostImageResponse] = []
    hashtags: List[str] = []
    is_published: bool
    moderation_status: str
    likes_count: int = 0
    comments_count: int = 0
    share_count: int = 0
    is_liked: bool = False
    is_saved: bool = False
    original_post_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PostListResponse(BaseModel):
    posts: List[PostResponse]
    total: int
    page: int
    page_size: int
    has_next: bool


# ==============================
# Comment Schemas
# ==============================

class CommentAuthorResponse(BaseModel):
    id: UUID
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None

    model_config = {"from_attributes": True}


class CreateCommentRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    parent_id: Optional[UUID] = None


class UpdateCommentRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class CommentResponse(BaseModel):
    id: UUID
    post_id: UUID
    author: CommentAuthorResponse
    content: str
    parent_id: Optional[UUID] = None
    replies_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CommentListResponse(BaseModel):
    comments: List[CommentResponse]
    total: int
    page: int
    page_size: int
