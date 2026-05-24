"""Invitation repository."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invitation import Invitation, InvitationStatus
from app.repositories.base import OrgScopedRepository


class InvitationRepository(OrgScopedRepository[Invitation]):
    """Organization-scoped data access for invitations."""

    model = Invitation

    async def list_ordered(self) -> Sequence[Invitation]:
        """List the organization's invitations, newest first."""
        stmt = self.scoped_select().order_by(Invitation.created_at.desc())
        result = await self.session.scalars(stmt)
        return result.all()

    async def get_pending_for_email(self, email: str) -> Invitation | None:
        """Return an outstanding pending invitation for the given email, if any."""
        stmt = self.scoped_select().where(
            Invitation.email == email.lower(),
            Invitation.status == InvitationStatus.PENDING,
        )
        return await self.session.scalar(stmt)


async def find_invitation_by_token(
    session: AsyncSession, token_hash: str
) -> Invitation | None:
    """Resolve an invitation by its token hash.

    Deliberately NOT organization-scoped: when accepting an invite the caller
    holds only the token, which is itself the credential. The organization is
    derived from the resolved invitation.
    """
    stmt = select(Invitation).where(Invitation.token_hash == token_hash)
    return await session.scalar(stmt)
