"""API key service: generate, list, revoke, and rotate keys."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.security import generate_api_key
from app.models.api_key import ApiKey
from app.repositories.api_key import ApiKeyRepository


class ApiKeyService:
    """Manages the lifecycle of an organization's ingestion API keys."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, organization_id: UUID, name: str, created_by_id: UUID
    ) -> tuple[ApiKey, str]:
        """Mint a key; returns the record and the full secret (shown once)."""
        full_key, prefix, key_hash = generate_api_key()
        api_key = ApiKey(
            name=name,
            key_prefix=prefix,
            key_hash=key_hash,
            created_by_id=created_by_id,
        )
        await ApiKeyRepository(self.session, organization_id).add(api_key)
        await self.session.commit()
        return api_key, full_key

    async def list_for_org(self, organization_id: UUID) -> Sequence[ApiKey]:
        return await ApiKeyRepository(
            self.session, organization_id
        ).list_ordered()

    async def revoke(self, organization_id: UUID, api_key_id: UUID) -> None:
        repository = ApiKeyRepository(self.session, organization_id)
        api_key = await self._require(repository, api_key_id)
        if api_key.revoked_at is None:
            api_key.revoked_at = datetime.now(UTC)
        await self.session.commit()

    async def rotate(
        self, organization_id: UUID, api_key_id: UUID, created_by_id: UUID
    ) -> tuple[ApiKey, str]:
        """Revoke an existing key and issue a fresh one keeping the same name."""
        repository = ApiKeyRepository(self.session, organization_id)
        old_key = await self._require(repository, api_key_id)
        if old_key.revoked_at is None:
            old_key.revoked_at = datetime.now(UTC)

        full_key, prefix, key_hash = generate_api_key()
        new_key = ApiKey(
            name=old_key.name,
            key_prefix=prefix,
            key_hash=key_hash,
            created_by_id=created_by_id,
        )
        await repository.add(new_key)
        await self.session.commit()
        return new_key, full_key

    @staticmethod
    async def _require(
        repository: ApiKeyRepository, api_key_id: UUID
    ) -> ApiKey:
        api_key = await repository.get(api_key_id)
        if api_key is None:
            raise NotFoundError("API key not found.")
        return api_key
