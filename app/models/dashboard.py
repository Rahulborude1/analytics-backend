"""Dashboard model — a collection of widgets, optionally shared publicly."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.widget import Widget


class Dashboard(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """A dashboard belonging to an organization.

    By default a dashboard is visible only to organization members. Setting a
    `public_token` exposes a read-only public link; clearing it revokes access.
    """

    __tablename__ = "dashboards"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    public_token: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    widgets: Mapped[list["Widget"]] = relationship(
        back_populates="dashboard",
        cascade="all, delete-orphan",
        order_by="Widget.created_at",
    )

    @property
    def is_public(self) -> bool:
        return self.public_token is not None
