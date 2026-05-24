"""Saved query model — a reusable, structured analytics query."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin


class SavedQuery(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """A named, reusable query.

    `spec` holds a structured `QuerySpec` (see `app/schemas/query.py`) as JSON,
    never raw SQL — the query engine compiles it to parameterized SQLAlchemy.
    """

    __tablename__ = "saved_queries"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
