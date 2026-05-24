"""Source service: CRUD for ingestion sources."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.security import generate_opaque_token
from app.models.source import Source, SourceType
from app.repositories.source import SourceRepository
from app.schemas.source import SourceCreateRequest, SourceUpdateRequest


class SourceService:
    """Manages an organization's ingestion sources."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, organization_id: UUID, data: SourceCreateRequest
    ) -> Source:
        source = Source(name=data.name, type=data.type, config=data.config)
        # Webhook sources need a token for their public receiver URL.
        if data.type == SourceType.WEBHOOK:
            source.webhook_token = generate_opaque_token()
        await SourceRepository(self.session, organization_id).add(source)
        await self.session.commit()
        return source

    async def list_for_org(self, organization_id: UUID) -> Sequence[Source]:
        return await SourceRepository(
            self.session, organization_id
        ).list_ordered()

    async def get(self, organization_id: UUID, source_id: UUID) -> Source:
        source = await SourceRepository(self.session, organization_id).get(
            source_id
        )
        if source is None:
            raise NotFoundError("Source not found.")
        return source

    async def update(
        self,
        organization_id: UUID,
        source_id: UUID,
        data: SourceUpdateRequest,
    ) -> Source:
        source = await self.get(organization_id, source_id)
        if data.name is not None:
            source.name = data.name
        if data.is_active is not None:
            source.is_active = data.is_active
        if data.config is not None:
            source.config = data.config
        await self.session.commit()
        return source

    async def delete(self, organization_id: UUID, source_id: UUID) -> None:
        """Soft-delete a source."""
        source = await self.get(organization_id, source_id)
        source.deleted_at = datetime.now(UTC)
        await self.session.commit()
