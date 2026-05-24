"""Saved query repository."""

from collections.abc import Sequence

from sqlalchemy import Select

from app.models.saved_query import SavedQuery
from app.repositories.base import OrgScopedRepository


class SavedQueryRepository(OrgScopedRepository[SavedQuery]):
    """Organization-scoped data access for saved queries."""

    model = SavedQuery

    def scoped_select(self) -> Select[tuple[SavedQuery]]:
        return super().scoped_select().where(SavedQuery.deleted_at.is_(None))

    async def list_ordered(self) -> Sequence[SavedQuery]:
        stmt = self.scoped_select().order_by(SavedQuery.created_at.desc())
        result = await self.session.scalars(stmt)
        return result.all()
