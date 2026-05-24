"""Organization service: organization details and team-member management."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models.membership import Membership, Role
from app.models.organization import Organization
from app.repositories.membership import MembershipRepository
from app.repositories.organization import OrganizationRepository
from app.schemas.organization import OrganizationUpdate


class OrganizationService:
    """Read/update an organization and manage its members."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, organization_id: UUID) -> Organization:
        organization = await OrganizationRepository(self.session).get(
            organization_id
        )
        if organization is None or organization.is_deleted:
            raise NotFoundError("Organization not found.")
        return organization

    async def update(
        self, organization_id: UUID, data: OrganizationUpdate
    ) -> Organization:
        organization = await self.get(organization_id)
        organization.name = data.name
        await self.session.commit()
        return organization

    async def list_members(
        self, organization_id: UUID
    ) -> Sequence[Membership]:
        return await MembershipRepository(
            self.session, organization_id
        ).list_with_users()

    async def change_member_role(
        self,
        organization_id: UUID,
        actor_role: Role,
        membership_id: UUID,
        new_role: Role,
    ) -> Membership:
        """Change a member's role, enforcing the role hierarchy."""
        repository = MembershipRepository(self.session, organization_id)
        membership = await self._require_membership(repository, membership_id)

        self._guard_hierarchy(actor_role, membership.role)
        self._guard_hierarchy(actor_role, new_role)
        await self._guard_last_owner(repository, membership, leaving=new_role)

        membership.role = new_role
        await self.session.commit()
        return membership

    async def remove_member(
        self,
        organization_id: UUID,
        actor_role: Role,
        membership_id: UUID,
    ) -> None:
        """Remove a member from the organization, enforcing the role hierarchy."""
        repository = MembershipRepository(self.session, organization_id)
        membership = await self._require_membership(repository, membership_id)

        self._guard_hierarchy(actor_role, membership.role)
        await self._guard_last_owner(repository, membership, leaving=None)

        await repository.delete(membership)
        await self.session.commit()

    @staticmethod
    async def _require_membership(
        repository: MembershipRepository, membership_id: UUID
    ) -> Membership:
        membership = await repository.get_with_user(membership_id)
        if membership is None:
            raise NotFoundError("Member not found.")
        return membership

    @staticmethod
    def _guard_hierarchy(actor_role: Role, target_role: Role) -> None:
        """Forbid acting on, or assigning, a role above the actor's own."""
        if target_role.level > actor_role.level:
            raise PermissionDeniedError(
                "You cannot manage a member or assign a role above your own."
            )

    @staticmethod
    async def _guard_last_owner(
        repository: MembershipRepository,
        membership: Membership,
        *,
        leaving: Role | None,
    ) -> None:
        """Prevent the organization from losing its final Owner.

        `leaving` is the member's new role, or None when they are being removed.
        """
        demoting_owner = membership.role == Role.OWNER and leaving != Role.OWNER
        if demoting_owner and await repository.count_by_role(Role.OWNER) <= 1:
            raise ConflictError(
                "The organization must keep at least one Owner."
            )
