"""Event model — the time-series fact table.

`events` is **range-partitioned by month** on `timestamp`. Postgres routes each
insert to the right monthly partition, which keeps indexes small and lets old
data be dropped a partition at a time. Because the partition key must be part
of any primary key, the PK is the composite ``(id, timestamp)``.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Event(Base):
    """A single analytics event ingested into an organization."""

    __tablename__ = "events"
    __table_args__ = (
        PrimaryKeyConstraint("id", "timestamp"),
        Index("ix_events_org_timestamp", "organization_id", "timestamp"),
        Index(
            "ix_events_org_name_timestamp",
            "organization_id",
            "event_name",
            "timestamp",
        ),
        Index("ix_events_properties", "properties", postgresql_using="gin"),
        {"postgresql_partition_by": "RANGE (timestamp)"},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, default=uuid.uuid4, nullable=False)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True
    )
    event_name: Mapped[str] = mapped_column(String(255), nullable=False)
    distinct_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # When the event occurred (the partition key).
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    # When the platform received the event.
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
