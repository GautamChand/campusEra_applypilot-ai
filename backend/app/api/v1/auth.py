"""
Hill Talks — Authentication API Router
Signup, Login, Token Refresh, Email Verification, OAuth.
"""

import asyncio
import json
import logging
import random
import secrets
import smtplib
import string
import urllib.parse
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func

from app.core.database import get_db, AsyncSessionLocal
from app.core.config import settings
from app.core.security import (
    hash_password, verify_password,
    create_access_token, create_refresh_token,
    decode_token, encrypt_secret,
)
from app.models.user import User, Profile, UserRole
from app.models.agent import AgentConfig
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
    # Check if email or username already exists (case-insensitive email)
    norm_email = request.email.strip().lower()
    norm_username = request.username.strip().lower()
    existing = await db.execute(
        select(User).where(
            or_(func.lower(User.email) == norm_email, func.lower(User.username) == norm_username)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already registered",
        )

    # Auto-promote configured admin emails
    role = UserRole.ADMIN if norm_email in settings.admin_emails_set else UserRole.STUDENT

    # Create user
    user = User(
        email=norm_email,
        username=norm_username,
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
    await db.commit()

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
    norm_email = request.email.strip().lower()
    result = await db.execute(
        select(User).where(func.lower(User.email) == norm_email)
    )
    user = result.scalar_one_or_none()

    if not user or not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password (if you joined with Google/Microsoft, use that button or reset password)",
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
    await db.commit()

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

    await db.commit()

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


# ==============================
# Google & Microsoft OAuth2 (Unified Auth + Mailbox Read)
# ==============================

def _frontend_base_url(request: Request, origin_hint: str | None = None) -> str:
    """Resolve the frontend origin safely from CORS/settings/request."""
    if origin_hint:
        hint = origin_hint.strip().rstrip("/")
        if hint in [o.rstrip("/") for o in settings.cors_origins_list] or hint.startswith("http://localhost"):
            return hint
    pub = (settings.APP_PUBLIC_URL or "").strip().rstrip("/")
    if pub and "localhost" not in pub:
        return pub
    for orig in settings.cors_origins_list:
        if orig.startswith("https://"):
            return orig.rstrip("/")
    return pub or "http://localhost:3000"


def _oauth_callback_url(request: Request, provider: str) -> str:
    """Resolve OAuth callback URL, upgrading localhost defaults behind TLS reverse proxies."""
    configured = (
        settings.GOOGLE_REDIRECT_URI if provider == "google" else settings.MICROSOFT_REDIRECT_URI
    ).strip()
    if configured and "localhost" not in configured:
        return configured
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}/api/v1/auth/oauth/{provider}/callback"


@router.get("/oauth/status")
async def oauth_status():
    """Report which mail OAuth providers are configured on this server."""
    return {
        "google_configured": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "microsoft_configured": bool(settings.MICROSOFT_CLIENT_ID and settings.MICROSOFT_CLIENT_SECRET),
    }


@router.get("/oauth/{provider}/start")
async def oauth_start(
    provider: str,
    request: Request,
    return_to: str = Query(default="/agent"),
    frontend_origin: str | None = Query(default=None),
):
    """Begin Google Mail or Microsoft Mail OAuth2 sign-in flow."""
    prov = provider.lower().strip()
    if prov not in ("google", "microsoft"):
        raise HTTPException(status_code=400, detail="Unsupported OAuth provider")

    fb_base = _frontend_base_url(request, frontend_origin)
    if prov == "google" and not (settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET):
        return RedirectResponse(f"{fb_base}/login?oauth_error=google_not_configured")
    if prov == "microsoft" and not (settings.MICROSOFT_CLIENT_ID and settings.MICROSOFT_CLIENT_SECRET):
        return RedirectResponse(f"{fb_base}/login?oauth_error=microsoft_not_configured")

    callback_uri = _oauth_callback_url(request, prov)
    state_token = create_access_token(
        data={
            "purpose": "oauth_state",
            "provider": prov,
            "return_to": return_to if return_to.startswith("/") else "/agent",
            "frontend_base": fb_base,
            "nonce": secrets.token_urlsafe(12),
        },
        expires_delta=timedelta(minutes=10),
    )

    if prov == "google":
        params = urllib.parse.urlencode({
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": callback_uri,
            "response_type": "code",
            "scope": "openid email profile https://www.googleapis.com/auth/gmail.readonly",
            "access_type": "offline",
            "prompt": "consent",
            "state": state_token,
        })
        return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")

    params = urllib.parse.urlencode({
        "client_id": settings.MICROSOFT_CLIENT_ID,
        "redirect_uri": callback_uri,
        "response_type": "code",
        "response_mode": "query",
        "scope": "openid email profile offline_access https://graph.microsoft.com/Mail.Read",
        "prompt": "select_account",
        "state": state_token,
    })
    return RedirectResponse(f"https://login.microsoftonline.com/common/oauth2/v2.0/authorize?{params}")


@router.get("/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
):
    """Complete Google/Microsoft OAuth2, provision or sign into user/admin, and store mailbox token."""
    prov = provider.lower().strip()
    fb_base = _frontend_base_url(request)
    return_to = "/agent"

    if error:
        return RedirectResponse(f"{fb_base}/login?oauth_error={urllib.parse.quote(error)}")
    if not code or not state:
        return RedirectResponse(f"{fb_base}/login?oauth_error=missing_code")

    try:
        state_payload = decode_token(state)
        if state_payload.get("purpose") != "oauth_state" or state_payload.get("provider") != prov:
            return RedirectResponse(f"{fb_base}/login?oauth_error=invalid_state")
        fb_base = state_payload.get("frontend_base") or fb_base
        return_to = state_payload.get("return_to") or "/agent"
    except Exception:
        return RedirectResponse(f"{fb_base}/login?oauth_error=expired_state")

    callback_uri = _oauth_callback_url(request, prov)
    oauth_email = ""
    oauth_name = ""
    oauth_sub = ""
    token_data: dict = {}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if prov == "google":
                tok_resp = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "code": code,
                        "client_id": settings.GOOGLE_CLIENT_ID,
                        "client_secret": settings.GOOGLE_CLIENT_SECRET,
                        "redirect_uri": callback_uri,
                        "grant_type": "authorization_code",
                    },
                )
                token_data = tok_resp.json()
                if tok_resp.status_code != 200 or not token_data.get("access_token"):
                    return RedirectResponse(f"{fb_base}/login?oauth_error=google_token_exchange_failed")
                ui_resp = await client.get(
                    "https://www.googleapis.com/oauth2/v2/userinfo",
                    headers={"Authorization": f"Bearer {token_data['access_token']}"},
                )
                ui = ui_resp.json()
                oauth_email = (ui.get("email") or "").strip().lower()
                oauth_name = ui.get("name") or ""
                oauth_sub = str(ui.get("id") or "")
            else:
                tok_resp = await client.post(
                    "https://login.microsoftonline.com/common/oauth2/v2.0/token",
                    data={
                        "code": code,
                        "client_id": settings.MICROSOFT_CLIENT_ID,
                        "client_secret": settings.MICROSOFT_CLIENT_SECRET,
                        "redirect_uri": callback_uri,
                        "grant_type": "authorization_code",
                    },
                )
                token_data = tok_resp.json()
                if tok_resp.status_code != 200 or not token_data.get("access_token"):
                    return RedirectResponse(f"{fb_base}/login?oauth_error=microsoft_token_exchange_failed")
                ui_resp = await client.get(
                    "https://graph.microsoft.com/v1.0/me",
                    headers={"Authorization": f"Bearer {token_data['access_token']}"},
                )
                ui = ui_resp.json()
                oauth_email = (ui.get("mail") or ui.get("userPrincipalName") or "").strip().lower()
                oauth_name = ui.get("displayName") or ""
                oauth_sub = str(ui.get("id") or "")
    except Exception as exc:
        logger.warning(f"OAuth callback error ({prov}): {exc}")
        return RedirectResponse(f"{fb_base}/login?oauth_error=oauth_network_error")

    if not oauth_email:
        return RedirectResponse(f"{fb_base}/login?oauth_error=email_missing")

    async with AsyncSessionLocal() as db:
        try:
            # Find or create User
            user = (await db.execute(
                select(User).where(func.lower(User.email) == oauth_email)
            )).scalar_one_or_none()

            is_admin_email = oauth_email in settings.admin_emails_set
            if not user:
                base_uname = "".join(c if c.isalnum() or c == "_" else "_" for c in oauth_email.split("@")[0].lower())[:36] or "user"
                uname = base_uname
                suffix = 1
                while (await db.execute(select(User).where(func.lower(User.username) == uname))).scalar_one_or_none():
                    uname = f"{base_uname}_{suffix}"
                    suffix += 1

                user = User(
                    email=oauth_email,
                    username=uname,
                    role=UserRole.ADMIN if is_admin_email else UserRole.STUDENT,
                    is_email_verified=True,
                    oauth_provider=prov,
                    oauth_id=oauth_sub or None,
                )
                db.add(user)
                await db.flush()
                profile = Profile(user_id=user.id, display_name=(oauth_name or uname)[:100])
                db.add(profile)
                await db.flush()
            else:
                if not user.is_active:
                    return RedirectResponse(f"{fb_base}/login?oauth_error=account_deactivated")
                if is_admin_email and user.role != UserRole.ADMIN:
                    user.role = UserRole.ADMIN
                user.is_email_verified = True
                if not user.oauth_provider:
                    user.oauth_provider = prov
                    user.oauth_id = oauth_sub or user.oauth_id
                user.last_login = datetime.now(timezone.utc)
                await db.flush()

            # Store encrypted OAuth mailbox token in AgentConfig so mailbox scan works seamlessly
            agent_cfg = (await db.execute(
                select(AgentConfig).where(AgentConfig.user_id == user.id)
            )).scalar_one_or_none()

            oauth_blob = encrypt_secret(json.dumps({
                "type": "oauth",
                "provider": prov,
                "access_token": token_data.get("access_token", ""),
                "refresh_token": token_data.get("refresh_token", ""),
                "expires_at": (
                    datetime.now(timezone.utc) + timedelta(seconds=int(token_data.get("expires_in", 3600)))
                ).isoformat(),
            }))
            mail_provider = "gmail_oauth" if prov == "google" else "outlook_oauth"

            if agent_cfg:
                agent_cfg.email_address = oauth_email
                agent_cfg.provider = mail_provider
                agent_cfg.encrypted_password = oauth_blob
                agent_cfg.is_active = True
            else:
                agent_cfg = AgentConfig(
                    user_id=user.id,
                    email_address=oauth_email,
                    encrypted_password=oauth_blob,
                    provider=mail_provider,
                    mode="smart",
                    daily_limit=10,
                    auto_apply_delay_minutes=240,
                    is_active=True,
                )
                db.add(agent_cfg)

            await db.commit()
            user_id_str = str(user.id)
            user_role = user.role
        except Exception as db_exc:
            await db.rollback()
            logger.error(f"OAuth DB save failed: {db_exc}")
            return RedirectResponse(f"{fb_base}/login?oauth_error=oauth_db_error")

    access_token = create_access_token(data={"sub": user_id_str})
    refresh_token = create_refresh_token(data={"sub": user_id_str})
    frag = urllib.parse.urlencode({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "return_to": "/admin" if user_role == UserRole.ADMIN and return_to == "/agent" else return_to,
    })
    return RedirectResponse(f"{fb_base}/auth/callback#{frag}")
