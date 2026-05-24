"""Dashboards: saved_queries, dashboards, and widgets.

Revision ID: 0003_dashboards
Revises: 0002_ingestion
Create Date: 2026-05-22

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_dashboards"
down_revision: str | None = "0002_ingestion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

widget_type_enum = postgresql.ENUM(
    "line", "bar", "pie", "kpi", "table", name="widget_type", create_type=False
)


def _timestamp_columns() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    widget_type_enum.create(op.get_bind(), checkfirst=True)

    # --- saved_queries -----------------------------------------------------
    op.create_table(
        "saved_queries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *_timestamp_columns(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"], ["users.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "ix_saved_queries_organization_id",
        "saved_queries",
        ["organization_id"],
    )

    # --- dashboards --------------------------------------------------------
    op.create_table(
        "dashboards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *_timestamp_columns(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=True),
        sa.Column("public_token", sa.String(length=64), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"], ["users.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "ix_dashboards_organization_id", "dashboards", ["organization_id"]
    )
    op.create_index(
        "ix_dashboards_public_token",
        "dashboards",
        ["public_token"],
        unique=True,
    )

    # --- widgets -----------------------------------------------------------
    op.create_table(
        "widgets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *_timestamp_columns(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("saved_query_id", sa.Uuid(), nullable=True),
        sa.Column("type", widget_type_enum, nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column(
            "config",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "position",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["dashboard_id"], ["dashboards.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["saved_query_id"], ["saved_queries.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "ix_widgets_organization_id", "widgets", ["organization_id"]
    )
    op.create_index("ix_widgets_dashboard_id", "widgets", ["dashboard_id"])


def downgrade() -> None:
    op.drop_table("widgets")
    op.drop_table("dashboards")
    op.drop_table("saved_queries")
    widget_type_enum.drop(op.get_bind(), checkfirst=True)
