"""
Hill Talks — Model Registry
Import all models here so Alembic and SQLAlchemy can discover them.
"""

from app.models.user import User, Profile, Follow, Block
from app.models.post import (
    Post, PostImage, Comment, Like, SavedPost,
    Hashtag, PostHashtag, Mention,
)
from app.models.message import (
    Conversation, ConversationMember, Message, MessageReaction,
)
from app.models.notification import Notification
from app.models.moderation import Report, ModerationLog
from app.models.job import Job, JobApplication, Resume
from app.models.agent import AgentConfig, ScannedJob, AgentApplication
from app.models.feedback import UserFeedback, DynamicConfig

__all__ = [
    "User", "Profile", "Follow", "Block",
    "Post", "PostImage", "Comment", "Like", "SavedPost",
    "Hashtag", "PostHashtag", "Mention",
    "Conversation", "ConversationMember", "Message", "MessageReaction",
    "Notification",
    "Report", "ModerationLog",
    "Job", "JobApplication", "Resume",
    "AgentConfig", "ScannedJob", "AgentApplication",
    "UserFeedback", "DynamicConfig",
]
