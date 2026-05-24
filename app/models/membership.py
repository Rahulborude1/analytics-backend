"""Membership model and the organization role hierarchy."""

import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.organization import Organization
    from app.models.user import User


class Role(enum.StrEnum):
    """Organization role, ordered Viewer < Analyst < Admin < Owner.

    Stored in the database as the lowercase string value.
    """

    VIEWER = "viewer"
    ANALYST = "analyst"
    ADMIN = "admin"
    OWNER = "owner"

    @property
    def level(self) -> int:
        """Numeric rank used for hierarchy comparisons."""
        return _ROLE_LEVELS[self]

    def can_act_as(self, required: "Role") -> bool:
        """Return True if this role meets or exceeds the `required` role."""
        return self.level >= required.level


_ROLE_LEVELS: dict[Role, int] = {
    Role.VIEWER: 1,
    Role.ANALYST: 2,
    Role.ADMIN: 3,
    Role.OWNER: 4,
}


class Membership(Base, UUIDMixin, TimestampMixin):
    """Joins a `User` to an `Organization` with a single `Role`.

    The unique (user, organization) constraint means a user has at most one
    role per organization.
    """

    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "organization_id", name="uq_membership_user_org"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[Role] = mapped_column(
        SAEnum(Role, name="role", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="memberships")
    organization: Mapped["Organization"] = relationship(
        back_populates="memberships"
    )
