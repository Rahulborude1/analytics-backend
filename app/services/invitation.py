"""Invitation service: create, list, revoke, and accept invitations."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.security import (
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
)
from app.models.invitation import Invitation, InvitationStatus
from app.models.membership import Membership, Role
from app.models.user import User
from app.repositories.invitation import (
    InvitationRepository,
    find_invitation_by_token,
)
from app.repositories.membership import MembershipRepository
from app.repositories.organization import OrganizationRepository
from app.repositories.user import UserRepository
from app.schemas.invitation import (
    AcceptInvitationRequest,
    InvitationCreateRequest,
)
from app.services.auth import AuthResult, issue_session

_INVITE_TTL_DAYS = 7


class InvitationService:
    """Manages the invitation lifecycle for invite-based team onboarding."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        organization_id: UUID,
        inviter: User,
        inviter_role: Role,
        data: InvitationCreateRequest,
    ) -> tuple[Invitation, str]:
        """Create a pending invitation; returns it plus the raw (one-time) token."""
        if data.role.level > inviter_role.level:
            raise PermissionDeniedError(
                "You cannot invite someone at a role above your own."
            )

        repository = InvitationRepository(self.session, organization_id)
        await self._ensure_invitable(organization_id, repository, data.email)

        raw_token = generate_opaque_token()
        invitation = Invitation(
            email=data.email.lower(),
            role=data.role,
            token_hash=hash_opaque_token(raw_token),
            status=InvitationStatus.PENDING,
            invited_by_id=inviter.id,
            expires_at=datetime.now(UTC) + timedelta(days=_INVITE_TTL_DAYS),
        )
        await repository.add(invitation)
        await self.session.commit()
        return invitation, raw_token

    async def list_for_org(
        self, organization_id: UUID
    ) -> Sequence[Invitation]:
        return await InvitationRepository(
            self.session, organization_id
        ).list_ordered()

    async def revoke(self, organization_id: UUID, invitation_id: UUID) -> None:
        repository = InvitationRepository(self.session, organization_id)
        invitation = await repository.get(invitation_id)
        if invitation is None:
            raise NotFoundError("Invitation not found.")
        if invitation.status != InvitationStatus.PENDING:
            raise ConflictError("Only pending invitations can be revoked.")
        invitation.status = InvitationStatus.REVOKED
        await self.session.commit()

    async def accept(self, data: AcceptInvitationRequest) -> AuthResult:
        """Accept an invitation: create the invitee's account and sign them in.

        This flow assumes the invitee does not yet have an account; if the
        email is already registered they are asked to sign in instead.
        """
        invitation = await find_invitation_by_token(
            self.session, hash_opaque_token(data.token)
        )
        if invitation is None:
            raise NotFoundError("Invitation not found.")
        if invitation.status != InvitationStatus.PENDING:
            raise ConflictError("This invitation is no longer open.")
        if invitation.expires_at <= datetime.now(UTC):
            invitation.status = InvitationStatus.EXPIRED
            await self.session.commit()
            raise ConflictError("This invitation has expired.")

        users = UserRepository(self.session)
        if await users.get_by_email(invitation.email) is not None:
            raise ConflictError(
                "An account with this email already exists; "
                "please sign in to join."
            )

        user = User(
            email=invitation.email.lower(),
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
        )
        await users.add(user)

        self.session.add(
            Membership(
                user_id=user.id,
                organization_id=invitation.organization_id,
                role=invitation.role,
            )
        )
        invitation.status = InvitationStatus.ACCEPTED
        invitation.accepted_at = datetime.now(UTC)
        await self.session.flush()

        organization = await OrganizationRepository(self.session).get(
            invitation.organization_id
        )
        if organization is None:
            raise NotFoundError("Organization not found.")

        result = await issue_session(
            self.session, user, organization, invitation.role
        )
        await self.session.commit()
        return result

    async def _ensure_invitable(
        self,
        organization_id: UUID,
        repository: InvitationRepository,
        email: str,
    ) -> None:
        """Reject the invite if the email is already a member or already invited."""
        existing_user = await UserRepository(self.session).get_by_email(email)
        if existing_user is not None:
            membership = await MembershipRepository(
                self.session, organization_id
            ).get_for_user(existing_user.id)
            if membership is not None:
                raise ConflictError(
                    "That person is already a member of this organization."
                )
        if await repository.get_pending_for_email(email) is not None:
            raise ConflictError(
                "A pending invitation for that email already exists."
            )
