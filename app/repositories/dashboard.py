"""Dashboard repository."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.dashboard import Dashboard
from app.repositories.base import OrgScopedRepository


class DashboardRepository(OrgScopedRepository[Dashboard]):
    """Organization-scoped data access for dashboards."""

    model = Dashboard

    def scoped_select(self) -> Select[tuple[Dashboard]]:
        return super().scoped_select().where(Dashboard.deleted_at.is_(None))

    async def list_ordered(self) -> Sequence[Dashboard]:
        stmt = self.scoped_select().order_by(Dashboard.created_at.desc())
        result = await self.session.scalars(stmt)
        return result.all()

    async def get_with_widgets(self, dashboard_id: UUID) -> Dashboard | None:
        """Fetch a dashboard (org-scoped) with its widgets eager-loaded."""
        stmt = (
            self.scoped_select()
            .where(Dashboard.id == dashboard_id)
            .options(selectinload(Dashboard.widgets))
        )
        return await self.session.scalar(stmt)


async def find_dashboard_by_public_token(
    session: AsyncSession, token: str
) -> Dashboard | None:
    """Resolve a publicly-shared dashboard by its token.

    Deliberately NOT organization-scoped: the token is the credential for the
    public, read-only dashboard view.
    """
    stmt = (
        select(Dashboard)
        .where(
            Dashboard.public_token == token,
            Dashboard.deleted_at.is_(None),
        )
        .options(selectinload(Dashboard.widgets))
    )
    return await session.scalar(stmt)
