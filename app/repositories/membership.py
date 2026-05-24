"""Membership repository."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.membership import Membership, Role
from app.repositories.base import OrgScopedRepository


class MembershipRepository(OrgScopedRepository[Membership]):
    """Organization-scoped data access for team memberships."""

    model = Membership

    async def get_for_user(self, user_id: UUID) -> Membership | None:
        """Return this user's membership within the repository's organization."""
        stmt = self.scoped_select().where(Membership.user_id == user_id)
        return await self.session.scalar(stmt)

    async def get_with_user(self, membership_id: UUID) -> Membership | None:
        """Fetch one membership (org-scoped) with its user eager-loaded."""
        stmt = (
            self.scoped_select()
            .where(Membership.id == membership_id)
            .options(selectinload(Membership.user))
        )
        return await self.session.scalar(stmt)

    async def list_with_users(self) -> Sequence[Membership]:
        """List the organization's memberships with their users eager-loaded."""
        stmt = (
            self.scoped_select()
            .options(selectinload(Membership.user))
            .order_by(Membership.created_at)
        )
        result = await self.session.scalars(stmt)
        return result.all()

    async def count_by_role(self, role: Role) -> int:
        """Count members holding the given role (used for last-owner checks)."""
        stmt = (
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.organization_id == self.organization_id,
                Membership.role == role,
            )
        )
        return await self.session.scalar(stmt) or 0


async def find_memberships_for_user(
    session: AsyncSession, user_id: UUID
) -> Sequence[Membership]:
    """Cross-organization lookup of every organization a user belongs to.

    Deliberately NOT organization-scoped: it is used at login to pick which
    organization the new session belongs to.
    """
    stmt = (
        select(Membership)
        .where(Membership.user_id == user_id)
        .order_by(Membership.created_at)
    )
    result = await session.scalars(stmt)
    return result.all()
