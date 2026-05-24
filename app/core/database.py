"""Database engines and session factories.

Two engines coexist by design:

* **Async engine** (asyncpg) — used by every FastAPI request via the `get_db`
  dependency.
* **Sync engine** (psycopg) — created lazily and used only inside Celery
  workers, which run synchronously. Keeping them separate avoids running an
  event loop inside the worker process (see the plan's design decisions).
"""

from collections.abc import AsyncGenerator, Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()

# --- Async engine (API requests) -------------------------------------------
async_engine: AsyncEngine = create_async_engine(
    _settings.database_url,
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=async_engine,
    expire_on_commit=False,
    autoflush=False,
)

# --- Sync engine (Celery workers) — created on first use -------------------
_sync_engine: object | None = None
_SyncSessionLocal: sessionmaker[Session] | None = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a request-scoped async session.

    Services own their transaction boundaries and commit explicitly; this
    dependency guarantees a rollback on any unhandled error and always closes
    the session.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def _get_sync_session_factory() -> sessionmaker[Session]:
    global _sync_engine, _SyncSessionLocal
    if _SyncSessionLocal is None:
        _sync_engine = create_engine(
            _settings.sync_database_url,
            echo=False,
            pool_pre_ping=True,
        )
        _SyncSessionLocal = sessionmaker(
            bind=_sync_engine,
            expire_on_commit=False,
            autoflush=False,
        )
    return _SyncSessionLocal


@contextmanager
def sync_session() -> Iterator[Session]:
    """Context manager yielding a synchronous session for Celery tasks.

    Commits on success, rolls back on error, and always closes.
    """
    factory = _get_sync_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def dispose_engines() -> None:
    """Dispose all engine connection pools (called on application shutdown)."""
    await async_engine.dispose()
    if _sync_engine is not None:
        _sync_engine.dispose()  # type: ignore[attr-defined]
