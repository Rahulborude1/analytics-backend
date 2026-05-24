"""Refresh token repository."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update

from app.models.refresh_token import RefreshToken
from app.repositories.base import BaseRepository


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    """Data access for refresh-token grants (scoped to a user, not a tenant)."""

    model = RefreshToken

    async def get_by_token_hash(self, token_hash: str) -> RefreshToken | None:
        """Resolve a refresh token by its stored SHA-256 hash."""
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return await self.session.scalar(stmt)

    async def revoke_all_for_user(self, user_id: UUID, *, at: datetime) -> None:
        """Revoke every still-active refresh token for a user.

        Used both on explicit logout-everywhere and when token reuse is
        detected (a compromised token family is killed wholesale).
        """
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=at)
        )
        await self.session.execute(stmt)
