"""
Hill Talks — Async Database Engine
SQLAlchemy 2.0 async setup with asyncpg driver.
Normalizes managed Postgres URLs (Neon, Supabase, Render) automatically.
"""

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings


def _prepare_async_db_url(raw_url: str) -> tuple[str, dict]:
    """
    Convert standard postgres:// or postgresql:// URLs to postgresql+asyncpg://
    and translate ?sslmode=require (Neon/Supabase) into asyncpg connect_args.
    """
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    parsed = urlparse(url)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    connect_args: dict = {}

    sslmode = params.pop("sslmode", None)
    params.pop("channel_binding", None)
    if sslmode and sslmode.lower() in {"require", "verify-ca", "verify-full"}:
        connect_args["ssl"] = "require"

    clean_query = urlencode(params)
    clean_url = urlunparse(parsed._replace(query=clean_query))
    return clean_url, connect_args


_db_url, _db_connect_args = _prepare_async_db_url(settings.DATABASE_URL)

# Async engine — uses asyncpg for PostgreSQL
engine = create_async_engine(
    _db_url,
    echo=settings.DEBUG,
    pool_size=10 if settings.APP_ENV == "production" else 20,
    max_overflow=10,
    pool_pre_ping=True,
    connect_args=_db_connect_args,
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
    pass


async def get_db() -> AsyncSession:
    """Dependency that provides a database session per request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
