"""Organization model — the tenant boundary of the platform."""

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.membership import Membership


class Organization(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """A tenant. Every domain resource (events, dashboards, ...) belongs to
    exactly one organization, and all tenant-scoped queries filter on its id.
    """

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
