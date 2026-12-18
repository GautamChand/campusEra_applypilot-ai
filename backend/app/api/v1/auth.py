"""
Hill Talks — Authentication API Router
Signup, Login, Token Refresh, Email Verification, OAuth.
"""

import asyncio
import logging
import random
import smtplib
import string
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_

from app.core.database import get_db
from app.core.config import settings
from app.core.security import (
    hash_password, verify_password,
    create_access_token, create_refresh_token,
    decode_token,
)
from app.models.user import User, Profile
from app.schemas.user import (
    SignupRequest, LoginRequest, TokenResponse,
    RefreshTokenRequest, VerifyEmailRequest,
    ForgotPasswordRequest, ResetPasswordRequest,
    UserResponse, ProfileResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)


def _generate_otp() -> str:
    """Generate a 6-digit OTP code."""
    return "".join(random.choices(string.digits, k=6))


def _build_user_response(user: User, followers_count: int = 0, following_count: int = 0) -> UserResponse:
    """Build a UserResponse from a User model instance."""
    profile_data = None
    if user.profile:
        profile_data = ProfileResponse.model_validate(user.profile)

    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        role=user.role.value if hasattr(user.role, "value") else user.role,
        is_verified=user.is_verified,
        is_email_verified=user.is_email_verified,
        profile=profile_data,
        followers_count=followers_count,
        following_count=following_count,
        created_at=user.created_at,
    )


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(request: SignupRequest, db: AsyncSession = Depends(get_db)):
    """Register a new user account."""
    # Check if email or username already exists
    existing = await db.execute(
        select(User).where(
            or_(User.email == request.email, User.username == request.username)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already registered",
        )

    # Auto-promote configured admin emails
    from app.models.user import UserRole
    role = UserRole.ADMIN if request.email.lower() in settings.admin_emails_set else UserRole.STUDENT

    # Create user
    user = User(
        email=request.email,
        username=request.username,
        password_hash=hash_password(request.password),
        role=role,
    )
    db.add(user)
    await db.flush()  # Get the user ID

    # Create default profile
    profile = Profile(
        user_id=user.id,
        display_name=request.display_name or request.username,
    )
    db.add(profile)
    await db.flush()

    # Reload user with profile relationship
    await db.refresh(user, ["profile"])

    # Generate tokens
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=_build_user_response(user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticate with email and password."""
    result = await db.execute(
        select(User).where(User.email == request.email)
    )
    user = result.scalar_one_or_none()

    if not user or not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    # Auto-promote configured admin emails on login if needed
    from app.models.user import UserRole
    if user.email.lower() in settings.admin_emails_set and user.role != UserRole.ADMIN:
        user.role = UserRole.ADMIN

    # Update last login
    user.last_login = datetime.now(timezone.utc)
    await db.flush()

    # Load profile
    await db.refresh(user, ["profile"])

    # Count followers/following
    from app.models.user import Follow
    followers_result = await db.execute(
        select(Follow).where(Follow.following_id == user.id)
    )
    following_result = await db.execute(
        select(Follow).where(Follow.follower_id == user.id)
    )
    followers_count = len(followers_result.scalars().all())
    following_count = len(following_result.scalars().all())

    # Generate tokens
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=_build_user_response(user, followers_count, following_count),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: RefreshTokenRequest, db: AsyncSession = Depends(get_db)):
    """Refresh an expired access token using a valid refresh token."""
    payload = decode_token(request.refresh_token)

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type — use refresh token",
        )

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
        )

    await db.refresh(user, ["profile"])

    access_token = create_access_token(data={"sub": str(user.id)})
    new_refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        user=_build_user_response(user),
    )


@router.post("/verify-email")
async def verify_email(request: VerifyEmailRequest, db: AsyncSession = Depends(get_db)):
    """Verify college email with OTP code."""
    result = await db.execute(
        select(User).where(User.email == request.email)
    )
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.verification_code != request.code:
        raise HTTPException(status_code=400, detail="Invalid verification code")

    if user.verification_code_expires and user.verification_code_expires < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Verification code expired")

    user.is_email_verified = True
    user.verification_code = None
    user.verification_code_expires = None

    return {"message": "Email verified successfully"}


@router.post("/forgot-password")
async def forgot_password(request: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Request a password reset (never exposes reset token in HTTP response)."""
    result = await db.execute(
        select(User).where(User.email == request.email)
    )
    user = result.scalar_one_or_none()

    # Always return uniform response to prevent email enumeration
    if not user:
        return {"message": "If the email exists, a reset link has been sent"}

    reset_token = create_access_token(
        data={"sub": str(user.id), "purpose": "reset"},
        expires_delta=timedelta(minutes=30),
    )
    reset_link = f"{settings.APP_PUBLIC_URL.rstrip('/')}/login?reset_token={reset_token}"

    if settings.SMTP_USER and settings.SMTP_PASSWORD:
        def _send_reset_email():
            msg = MIMEText(
                f"Hi {user.username},\n\n"
                f"Use this link within 30 minutes to reset your password:\n{reset_link}\n\n"
                f"If you did not request this, ignore this email."
            )
            msg["Subject"] = f"{settings.APP_NAME} — Password Reset"
            msg["From"] = settings.SMTP_FROM_EMAIL
            msg["To"] = user.email
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)

        try:
            await asyncio.to_thread(_send_reset_email)
        except Exception as e:
            logger.warning(f"Failed to send password reset email to {user.email}: {e}")
    else:
        logger.warning(f"SMTP not configured; password reset requested for user={user.id} (token suppressed from HTTP response)")

    return {"message": "If the email exists, a reset link has been sent"}


@router.post("/reset-password")
async def reset_password(request: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Complete password reset using a signed reset JWT."""
    payload = decode_token(request.token)
    if payload.get("purpose") != "reset" or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid password reset token",
        )

    user_id = payload.get("sub")
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.password_hash = hash_password(request.new_password)
    await db.flush()
    return {"message": "Password reset successfully"}
