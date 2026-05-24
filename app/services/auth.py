"""Authentication service: signup, login, token refresh, and logout.

Services own their transaction boundaries — each public method commits exactly
once on success. `issue_session` is shared with the invitation service so token
minting lives in one place.
"""

import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.models.membership import Membership, Role
from app.models.organization import Organization
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.membership import (
    MembershipRepository,
    find_memberships_for_user,
)
from app.repositories.organization import OrganizationRepository
from app.repositories.refresh_token import RefreshTokenRepository
from app.repositories.user import UserRepository
from app.schemas.auth import LoginRequest, SignupRequest

_settings = get_settings()


@dataclass
class AuthResult:
    """The outcome of a successful authentication: tokens plus session context."""

    user: User
    organization: Organization
    role: Role
    access_token: str
    refresh_token: str
    expires_in: int


def _slugify(value: str) -> str:
    """Reduce a name to a URL-safe slug fragment."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower().strip()).strip("-")[:60]


async def issue_session(
    session: AsyncSession,
    user: User,
    organization: Organization,
    role: Role,
) -> AuthResult:
    """Mint an access token and persist a fresh (hashed) refresh token."""
    access_token = create_access_token(
        user_id=user.id, organization_id=organization.id, role=role.value
    )
    raw_refresh_token = generate_opaque_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            organization_id=organization.id,
            token_hash=hash_opaque_token(raw_refresh_token),
            expires_at=datetime.now(UTC)
            + timedelta(days=_settings.refresh_token_expire_days),
        )
    )
    await session.flush()
    return AuthResult(
        user=user,
        organization=organization,
        role=role,
        access_token=access_token,
        refresh_token=raw_refresh_token,
        expires_in=_settings.access_token_expire_minutes * 60,
    )


class AuthService:
    """Orchestrates the authentication lifecycle."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def signup(self, data: SignupRequest) -> AuthResult:
        """Register a user, create their organization, and make them its Owner."""
        users = UserRepository(self.session)
        if await users.get_by_email(data.email) is not None:
            raise ConflictError("An account with this email already exists.")

        user = User(
            email=data.email.lower(),
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
        )
        await users.add(user)

        organizations = OrganizationRepository(self.session)
        organization = Organization(
            name=data.organization_name,
            slug=await self._unique_slug(organizations, data.organization_name),
        )
        await organizations.add(organization)

        self.session.add(
            Membership(
                user_id=user.id,
                organization_id=organization.id,
                role=Role.OWNER,
            )
        )
        await self.session.flush()

        result = await issue_session(self.session, user, organization, Role.OWNER)
        await self.session.commit()
        return result

    async def login(self, data: LoginRequest) -> AuthResult:
        """Verify credentials and start a session in the user's organization."""
        user = await UserRepository(self.session).get_by_email(data.email)
        if user is None or not verify_password(
            data.password, user.hashed_password
        ):
            raise AuthenticationError("Invalid email or password.")
        if not user.is_active:
            raise AuthenticationError("This account is inactive.")

        memberships = await find_memberships_for_user(self.session, user.id)
        if not memberships:
            raise AuthenticationError("This account has no organization.")
        membership = memberships[0]  # the earliest-joined organization

        organization = await OrganizationRepository(self.session).get(
            membership.organization_id
        )
        if organization is None:
            raise AuthenticationError("This account has no organization.")

        result = await issue_session(
            self.session, user, organization, membership.role
        )
        await self.session.commit()
        return result

    async def refresh(self, raw_refresh_token: str) -> AuthResult:
        """Rotate a refresh token, detecting reuse of an already-spent token."""
        tokens = RefreshTokenRepository(self.session)
        stored = await tokens.get_by_token_hash(
            hash_opaque_token(raw_refresh_token)
        )
        if stored is None:
            raise AuthenticationError("Invalid refresh token.")

        now = datetime.now(UTC)
        if stored.revoked_at is not None:
            # A revoked token presented again means the token chain leaked:
            # revoke the whole family so any attacker copy is dead too.
            await tokens.revoke_all_for_user(stored.user_id, at=now)
            await self.session.commit()
            raise AuthenticationError(
                "Refresh token reuse detected; please sign in again."
            )
        if stored.expires_at <= now:
            raise AuthenticationError("Refresh token has expired.")

        user = await UserRepository(self.session).get(stored.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("This account is inactive.")

        # Re-read the membership so a role change since login takes effect.
        membership = await MembershipRepository(
            self.session, stored.organization_id
        ).get_for_user(stored.user_id)
        if membership is None:
            raise AuthenticationError("Organization membership no longer exists.")

        organization = await OrganizationRepository(self.session).get(
            stored.organization_id
        )
        if organization is None:
            raise AuthenticationError("Organization no longer exists.")

        stored.revoked_at = now  # spend (rotate) the presented token
        result = await issue_session(
            self.session, user, organization, membership.role
        )
        await self.session.commit()
        return result

    async def logout(self, raw_refresh_token: str) -> None:
        """Revoke the presented refresh token (idempotent)."""
        tokens = RefreshTokenRepository(self.session)
        stored = await tokens.get_by_token_hash(
            hash_opaque_token(raw_refresh_token)
        )
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
        await self.session.commit()

    async def _unique_slug(
        self, repository: OrganizationRepository, name: str
    ) -> str:
        """Derive an organization slug that is not yet taken."""
        base = _slugify(name) or "org"
        slug = base
        for _ in range(5):
            if await repository.get_by_slug(slug) is None:
                return slug
            slug = f"{base}-{secrets.token_hex(3)}"
        return f"{base}-{secrets.token_hex(8)}"
