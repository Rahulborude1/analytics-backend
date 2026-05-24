"""Data source model — the channels events arrive through."""

import enum
import uuid
from typing import Any

from sqlalchemy import Boolean, ForeignKey, String, Uuid, text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin


class SourceType(enum.StrEnum):
    """How events for a source are delivered."""

    API = "api"          # pushed to the event API with an API key
    CSV = "csv"          # bulk-loaded from an uploaded CSV file
    WEBHOOK = "webhook"  # received at a per-source webhook URL


class Source(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """A named ingestion channel within an organization.

    Webhook sources additionally carry a unique ``webhook_token`` that forms
    their public receiver URL.
    """

    __tablename__ = "sources"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[SourceType] = mapped_column(
        SAEnum(
            SourceType,
            name="source_type",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    webhook_token: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    @property
    def webhook_url(self) -> str | None:
        """Public receiver path for a webhook source (None for other types)."""
        if self.webhook_token is None:
            return None
        return f"/api/v1/webhooks/{self.webhook_token}"
