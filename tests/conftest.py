"""Pytest fixtures: an isolated test database and an HTTP client.

Every test runs against a freshly-rebuilt schema, which is what isolates tests
from one another. Within a test, sessions commit for real — this is required
because the eager Celery ingestion task writes over a *separate* synchronous
connection and must see rows the API has already committed.
"""

from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import NullPool, create_engine, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  — register every model on Base.metadata
from app.core import database as database_module
from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from app.models.base import Base
from app.tasks.celery_app import celery_app

_settings = get_settings()
_BASE_URL = _settings.database_url.rsplit("/", 1)[0]
TEST_DATABASE_URL = f"{_BASE_URL}/analytics_test"
_ADMIN_DATABASE_URL = f"{_BASE_URL}/postgres"
_SYNC_TEST_URL = TEST_DATABASE_URL.replace("+asyncpg", "+psycopg")

# Run Celery tasks inline so ingestion can be asserted end-to-end.
celery_app.conf.task_always_eager = True
celery_app.conf.task_eager_propagates = True

# Repoint the worker's synchronous engine at the test database. NullPool keeps
# every task on a fresh connection, so a per-test schema rebuild is never seen
# through a stale pooled connection.
database_module._sync_engine = create_engine(_SYNC_TEST_URL, poolclass=NullPool)
database_module._SyncSessionLocal = sessionmaker(
    bind=database_module._sync_engine,
    expire_on_commit=False,
    autoflush=False,
)


async def _ensure_test_database() -> None:
    """Create the dedicated `analytics_test` database if it does not exist."""
    engine = create_async_engine(_ADMIN_DATABASE_URL, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = 'analytics_test'")
            )
            if not exists:
                await connection.execute(
                    text('CREATE DATABASE "analytics_test"')
                )
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def test_engine() -> AsyncGenerator[AsyncEngine, None]:
    """Rebuild the schema in the test database and yield its engine."""
    await _ensure_test_database()
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
        await connection.run_sync(Base.metadata.create_all)
        # `events` is partitioned — add a catch-all partition so it accepts rows.
        await connection.execute(
            text("CREATE TABLE events_default PARTITION OF events DEFAULT")
        )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def client(
    test_engine: AsyncEngine,
) -> AsyncGenerator[AsyncClient, None]:
    """An HTTP client; each request gets its own committing DB session."""
    session_factory = async_sessionmaker(
        bind=test_engine, expire_on_commit=False, autoflush=False
    )

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(
            transport=transport, base_url="http://test"
        ) as http_client:
            yield http_client
    finally:
        app.dependency_overrides.clear()
