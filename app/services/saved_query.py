"""Saved query service: CRUD plus running queries through the engine."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.saved_query import SavedQuery
from app.repositories.saved_query import SavedQueryRepository
from app.schemas.query import QueryResult, QuerySpec, TimeRange
from app.schemas.saved_query import (
    SavedQueryCreateRequest,
    SavedQueryUpdateRequest,
)
from app.services.query_engine import QueryEngine


class SavedQueryService:
    """Manages saved queries and runs them via the query engine."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        organization_id: UUID,
        created_by_id: UUID,
        data: SavedQueryCreateRequest,
    ) -> SavedQuery:
        saved = SavedQuery(
            name=data.name,
            spec=data.spec.model_dump(mode="json"),
            created_by_id=created_by_id,
        )
        await SavedQueryRepository(self.session, organization_id).add(saved)
        await self.session.commit()
        return saved

    async def list_for_org(
        self, organization_id: UUID
    ) -> Sequence[SavedQuery]:
        return await SavedQueryRepository(
            self.session, organization_id
        ).list_ordered()

    async def get(
        self, organization_id: UUID, saved_query_id: UUID
    ) -> SavedQuery:
        saved = await SavedQueryRepository(self.session, organization_id).get(
            saved_query_id
        )
        if saved is None:
            raise NotFoundError("Saved query not found.")
        return saved

    async def update(
        self,
        organization_id: UUID,
        saved_query_id: UUID,
        data: SavedQueryUpdateRequest,
    ) -> SavedQuery:
        saved = await self.get(organization_id, saved_query_id)
        if data.name is not None:
            saved.name = data.name
        if data.spec is not None:
            saved.spec = data.spec.model_dump(mode="json")
        await self.session.commit()
        return saved

    async def delete(
        self, organization_id: UUID, saved_query_id: UUID
    ) -> None:
        saved = await self.get(organization_id, saved_query_id)
        saved.deleted_at = datetime.now(UTC)
        await self.session.commit()

    async def run_saved(
        self,
        organization_id: UUID,
        saved_query_id: UUID,
        time_range_override: TimeRange | None = None,
    ) -> QueryResult:
        """Execute a stored query, optionally overriding its time range."""
        saved = await self.get(organization_id, saved_query_id)
        spec = apply_time_range(
            QuerySpec.model_validate(saved.spec), time_range_override
        )
        return await QueryEngine(self.session).run(organization_id, spec)

    async def run_spec(
        self, organization_id: UUID, spec: QuerySpec
    ) -> QueryResult:
        """Execute an ad-hoc query spec without saving it."""
        return await QueryEngine(self.session).run(organization_id, spec)


def apply_time_range(
    spec: QuerySpec, override: TimeRange | None
) -> QuerySpec:
    """Return `spec` with a relative time-range override applied, if given."""
    if override is None or override is TimeRange.CUSTOM:
        return spec
    return spec.model_copy(
        update={"time_range": override, "start": None, "end": None}
    )
