"""Data ingestion: api_keys, sources, and the partitioned events table.

Revision ID: 0002_ingestion
Revises: 0001_auth
Create Date: 2026-05-22

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_ingestion"
down_revision: str | None = "0001_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

source_type_enum = postgresql.ENUM(
    "api", "csv", "webhook", name="source_type", create_type=False
)

# Monthly partitions seeded by this migration: Jan 2026 .. Mar 2027.
_SEED_PARTITION_MONTHS = 15
_SEED_START_YEAR = 2026


def upgrade() -> None:
    source_type_enum.create(op.get_bind(), checkfirst=True)

    # --- api_keys ----------------------------------------------------------
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"], ["users.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "ix_api_keys_organization_id", "api_keys", ["organization_id"]
    )
    op.create_index(
        "ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True
    )

    # --- sources -----------------------------------------------------------
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("type", source_type_enum, nullable=False),
        sa.Column(
            "config",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("webhook_token", sa.String(length=64), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_sources_organization_id", "sources", ["organization_id"]
    )
    op.create_index(
        "ix_sources_webhook_token", "sources", ["webhook_token"], unique=True
    )

    # --- events (range-partitioned by month on `timestamp`) ----------------
    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("event_name", sa.String(length=255), nullable=False),
        sa.Column("distinct_id", sa.String(length=255), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "properties",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], ondelete="SET NULL"
        ),
        # The partition key must be part of the primary key.
        sa.PrimaryKeyConstraint("id", "timestamp"),
        postgresql_partition_by="RANGE (timestamp)",
    )
    op.create_index(
        "ix_events_org_timestamp", "events", ["organization_id", "timestamp"]
    )
    op.create_index(
        "ix_events_org_name_timestamp",
        "events",
        ["organization_id", "event_name", "timestamp"],
    )
    op.create_index(
        "ix_events_properties",
        "events",
        ["properties"],
        postgresql_using="gin",
    )

    # Seed monthly partitions plus a catch-all DEFAULT partition so an insert
    # never fails for want of a partition.
    for offset in range(_SEED_PARTITION_MONTHS):
        year = _SEED_START_YEAR + offset // 12
        month = offset % 12 + 1
        next_year = year + month // 12
        next_month = month % 12 + 1
        op.execute(
            f"CREATE TABLE events_{year}_{month:02d} PARTITION OF events "
            f"FOR VALUES FROM ('{year}-{month:02d}-01') "
            f"TO ('{next_year}-{next_month:02d}-01')"
        )
    op.execute("CREATE TABLE events_default PARTITION OF events DEFAULT")


def downgrade() -> None:
    op.drop_table("events")  # also drops its partitions
    op.drop_table("sources")
    op.drop_table("api_keys")
    source_type_enum.drop(op.get_bind(), checkfirst=True)
