"""Data source repository."""

from collections.abc import Sequence

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.source import Source
from app.repositories.base import OrgScopedRepository


class SourceRepository(OrgScopedRepository[Source]):
    """Organization-scoped data access for ingestion sources.

    Soft-deleted sources are excluded from every read.
    """

    model = Source

    def scoped_select(self) -> Select[tuple[Source]]:
        return super().scoped_select().where(Source.deleted_at.is_(None))

    async def list_ordered(self) -> Sequence[Source]:
        stmt = self.scoped_select().order_by(Source.created_at.desc())
        result = await self.session.scalars(stmt)
        return result.all()


async def find_source_by_webhook_token(
    session: AsyncSession, token: str
) -> Source | None:
    """Resolve a source by its webhook token.

    Deliberately NOT organization-scoped: the token is the credential for the
    public webhook receiver endpoint.
    """
    stmt = select(Source).where(
        Source.webhook_token == token,
        Source.deleted_at.is_(None),
    )
    return await session.scalar(stmt)
