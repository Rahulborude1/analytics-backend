"""Seed the database with a realistic demo dataset.

Idempotent: if the demo organization already exists the script does nothing,
so it is safe to run repeatedly.

Run inside the API container:

    docker compose exec api python scripts/seed.py
"""

import asyncio
import random
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, async_engine
from app.core.security import (
    generate_api_key,
    generate_opaque_token,
    hash_password,
)
from app.models.api_key import ApiKey
from app.models.dashboard import Dashboard
from app.models.event import Event
from app.models.membership import Membership, Role
from app.models.organization import Organization
from app.models.saved_query import SavedQuery
from app.models.source import Source, SourceType
from app.models.user import User
from app.models.widget import Widget, WidgetType
from app.schemas.query import Interval, Measure, QuerySpec, TimeRange

DEMO_PASSWORD = "demo-password-123"
_OWNER_EMAIL = "owner@demo.analytics"

_EVENT_COUNT = 3000
_EVENT_NAMES = ["page_view", "click", "signup", "purchase"]
_COUNTRIES = ["US", "UK", "DE", "IN", "BR"]
_PLANS = ["free", "pro", "enterprise"]
_PURCHASE_AMOUNTS = [9, 19, 49, 99, 199]
_SEED_DAYS = 30


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        already = await session.scalar(
            select(User).where(User.email == _OWNER_EMAIL)
        )
        if already is not None:
            print("Demo data already present — nothing to do.")
            return

        organization = Organization(
            name="Acme Analytics", slug="acme-analytics-demo"
        )
        session.add(organization)
        await session.flush()

        owner = await _create_team(session, organization)
        full_api_key = await _create_api_key(session, organization, owner)
        api_source = await _create_sources(session, organization)
        await _create_events(session, organization, api_source)
        saved_queries = await _create_saved_queries(
            session, organization, owner
        )
        await _create_dashboard(session, organization, owner, saved_queries)

        await session.commit()

    await async_engine.dispose()
    _print_summary(full_api_key)


async def _create_team(
    session: AsyncSession, organization: Organization
) -> User:
    """Create one user per role; return the Owner."""
    owner: User | None = None
    for role in Role:
        user = User(
            email=f"{role.value}@demo.analytics",
            hashed_password=hash_password(DEMO_PASSWORD),
            full_name=f"Demo {role.value.title()}",
        )
        session.add(user)
        await session.flush()
        session.add(
            Membership(
                user_id=user.id,
                organization_id=organization.id,
                role=role,
            )
        )
        if role is Role.OWNER:
            owner = user
    await session.flush()
    assert owner is not None
    return owner


async def _create_api_key(
    session: AsyncSession, organization: Organization, owner: User
) -> str:
    full_key, prefix, key_hash = generate_api_key()
    session.add(
        ApiKey(
            organization_id=organization.id,
            name="Demo Ingestion Key",
            key_prefix=prefix,
            key_hash=key_hash,
            created_by_id=owner.id,
        )
    )
    return full_key


async def _create_sources(
    session: AsyncSession, organization: Organization
) -> Source:
    """Create one source of each type; return the API source."""
    api_source = Source(
        organization_id=organization.id, name="Web App", type=SourceType.API
    )
    sources = [
        api_source,
        Source(
            organization_id=organization.id,
            name="CRM Export",
            type=SourceType.CSV,
        ),
        Source(
            organization_id=organization.id,
            name="Stripe Webhook",
            type=SourceType.WEBHOOK,
            webhook_token=generate_opaque_token(),
        ),
    ]
    session.add_all(sources)
    await session.flush()
    return api_source


async def _create_events(
    session: AsyncSession,
    organization: Organization,
    source: Source,
) -> None:
    """Generate demo events spread across the last 30 days."""
    rng = random.Random(42)
    distinct_ids = [f"user-{i}" for i in range(200)]
    now = datetime.now(UTC)
    rows = []
    for _ in range(_EVENT_COUNT):
        name = rng.choice(_EVENT_NAMES)
        properties: dict[str, object] = {
            "country": rng.choice(_COUNTRIES),
            "plan": rng.choice(_PLANS),
        }
        if name == "purchase":
            properties["amount"] = rng.choice(_PURCHASE_AMOUNTS)
        rows.append(
            {
                "id": uuid4(),
                "organization_id": organization.id,
                "source_id": source.id,
                "event_name": name,
                "distinct_id": rng.choice(distinct_ids),
                "timestamp": now
                - timedelta(minutes=rng.randint(0, _SEED_DAYS * 24 * 60)),
                "properties": properties,
                "ingested_at": now,
            }
        )
    await session.execute(insert(Event), rows)


async def _create_saved_queries(
    session: AsyncSession, organization: Organization, owner: User
) -> dict[str, SavedQuery]:
    specs = {
        "total": (
            "Total Events",
            QuerySpec(measure=Measure.COUNT, time_range=TimeRange.LAST_30D),
        ),
        "daily": (
            "Daily Activity",
            QuerySpec(
                measure=Measure.COUNT,
                interval=Interval.DAY,
                time_range=TimeRange.LAST_30D,
            ),
        ),
        "by_country": (
            "Events by Country",
            QuerySpec(
                measure=Measure.COUNT,
                breakdown="country",
                time_range=TimeRange.LAST_30D,
            ),
        ),
        "revenue": (
            "Revenue",
            QuerySpec(
                measure=Measure.SUM,
                measure_property="amount",
                event_name="purchase",
                time_range=TimeRange.LAST_30D,
            ),
        ),
    }
    saved: dict[str, SavedQuery] = {}
    for key, (name, spec) in specs.items():
        saved_query = SavedQuery(
            organization_id=organization.id,
            name=name,
            spec=spec.model_dump(mode="json"),
            created_by_id=owner.id,
        )
        session.add(saved_query)
        saved[key] = saved_query
    await session.flush()
    return saved


async def _create_dashboard(
    session: AsyncSession,
    organization: Organization,
    owner: User,
    saved_queries: dict[str, SavedQuery],
) -> None:
    dashboard = Dashboard(
        organization_id=organization.id,
        name="Web Analytics Overview",
        description="Traffic, engagement, and revenue at a glance.",
        created_by_id=owner.id,
    )
    session.add(dashboard)
    await session.flush()

    layout = [
        ("total", WidgetType.KPI, "Total Events", {"x": 0, "y": 0, "w": 3, "h": 2}),
        ("revenue", WidgetType.KPI, "Revenue", {"x": 3, "y": 0, "w": 3, "h": 2}),
        ("daily", WidgetType.LINE, "Daily Activity", {"x": 6, "y": 0, "w": 6, "h": 4}),
        ("by_country", WidgetType.BAR, "Events by Country", {"x": 0, "y": 2, "w": 6, "h": 4}),
    ]
    session.add_all(
        Widget(
            organization_id=organization.id,
            dashboard_id=dashboard.id,
            saved_query_id=saved_queries[key].id,
            type=widget_type,
            title=title,
            position=position,
        )
        for key, widget_type, title, position in layout
    )


def _print_summary(full_api_key: str) -> None:
    print("Demo data seeded successfully.")
    print("-" * 56)
    print("Organization : Acme Analytics")
    print(f"Login        : {_OWNER_EMAIL}  (also admin@ / analyst@ /")
    print("               viewer@demo.analytics)")
    print(f"Password     : {DEMO_PASSWORD}")
    print(f"API key      : {full_api_key}")
    print(f"Events       : {_EVENT_COUNT:,}")
    print("Dashboard    : Web Analytics Overview (4 widgets)")
    print("-" * 56)


if __name__ == "__main__":
    asyncio.run(seed())
