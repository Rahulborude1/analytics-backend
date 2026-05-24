"""Repository base classes.

The repository layer owns all SQLAlchemy query construction — services and
routers never build statements directly. `OrgScopedRepository` is the single
enforcement point for tenant data isolation.
"""

from collections.abc import Sequence
from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Async data-access object for a single ORM model."""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, entity_id: UUID) -> ModelT | None:
        """Fetch a row by primary key (no tenant scoping)."""
        return await self.session.get(self.model, entity_id)

    async def add(self, instance: ModelT) -> ModelT:
        """Stage a new row and flush so generated defaults are populated."""
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def delete(self, instance: ModelT) -> None:
        """Hard-delete a row."""
        await self.session.delete(instance)
        await self.session.flush()


class OrgScopedRepository(BaseRepository[ModelT]):
    """A repository whose every query is constrained to one organization.

    Subclasses operate on models that carry an `organization_id`. Constructing
    the repository with the active organization id and routing all reads
    through `scoped_select()` means a caller cannot accidentally touch another
    tenant's rows — this is the tenant-isolation chokepoint.
    """

    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        super().__init__(session)
        self.organization_id = organization_id

    def scoped_select(self) -> Select[tuple[ModelT]]:
        """Return a SELECT already filtered to this repository's organization."""
        # `model` always carries `organization_id` for OrgScoped subclasses;
        # the base `Base` type cannot express that, hence the ignore.
        return select(self.model).where(
            self.model.organization_id == self.organization_id  # type: ignore[attr-defined]
        )

    async def get(self, entity_id: UUID) -> ModelT | None:
        stmt = self.scoped_select().where(
            self.model.id == entity_id  # type: ignore[attr-defined]
        )
        return await self.session.scalar(stmt)

    async def list_all(self) -> Sequence[ModelT]:
        result = await self.session.scalars(self.scoped_select())
        return result.all()

    async def add(self, instance: ModelT) -> ModelT:
        """Add a row, forcing it into this repository's organization."""
        instance.organization_id = self.organization_id  # type: ignore[attr-defined]
        return await super().add(instance)
