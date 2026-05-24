"""Widget repository."""

from collections.abc import Sequence
from uuid import UUID

from app.models.widget import Widget
from app.repositories.base import OrgScopedRepository


class WidgetRepository(OrgScopedRepository[Widget]):
    """Organization-scoped data access for widgets."""

    model = Widget

    async def list_for_dashboard(
        self, dashboard_id: UUID
    ) -> Sequence[Widget]:
        stmt = (
            self.scoped_select()
            .where(Widget.dashboard_id == dashboard_id)
            .order_by(Widget.created_at)
        )
        result = await self.session.scalars(stmt)
        return result.all()
