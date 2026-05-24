"""API key repository."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_key import ApiKey
from app.repositories.base import OrgScopedRepository


class ApiKeyRepository(OrgScopedRepository[ApiKey]):
    """Organization-scoped data access for API keys."""

    model = ApiKey

    async def list_ordered(self) -> Sequence[ApiKey]:
        """List the organization's API keys, newest first."""
        stmt = self.scoped_select().order_by(ApiKey.created_at.desc())
        result = await self.session.scalars(stmt)
        return result.all()


async def find_api_key_by_hash(
    session: AsyncSession, key_hash: str
) -> ApiKey | None:
    """Resolve an API key by its hash.

    Deliberately NOT organization-scoped: the key itself is the credential,
    and the organization is derived from the resolved key.
    """
    stmt = select(ApiKey).where(ApiKey.key_hash == key_hash)
    return await session.scalar(stmt)
