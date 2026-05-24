"""Widget model — one visualization on a dashboard."""

import enum
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.dashboard import Dashboard


class WidgetType(enum.StrEnum):
    """The chart kind a widget renders."""

    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    KPI = "kpi"
    TABLE = "table"


class Widget(Base, UUIDMixin, TimestampMixin):
    """A single visualization bound to a saved query and placed on a dashboard.

    `organization_id` is denormalized from the dashboard so widgets can be
    fetched directly through the org-scoped repository.
    """

    __tablename__ = "widgets"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dashboard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("dashboards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    saved_query_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("saved_queries.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[WidgetType] = mapped_column(
        SAEnum(
            WidgetType,
            name="widget_type",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    # Grid placement: {x, y, w, h}.
    position: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    dashboard: Mapped["Dashboard"] = relationship(back_populates="widgets")
