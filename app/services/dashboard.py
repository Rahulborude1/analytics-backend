"""Dashboard service: dashboards, widgets, and public sharing."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.core.security import generate_opaque_token
from app.models.dashboard import Dashboard
from app.models.widget import Widget
from app.repositories.dashboard import (
    DashboardRepository,
    find_dashboard_by_public_token,
)
from app.repositories.saved_query import SavedQueryRepository
from app.repositories.widget import WidgetRepository
from app.schemas.dashboard import DashboardCreateRequest, DashboardUpdateRequest
from app.schemas.query import QueryResult, QuerySpec, TimeRange
from app.schemas.widget import WidgetCreateRequest, WidgetUpdateRequest
from app.services.query_engine import QueryEngine
from app.services.saved_query import apply_time_range


class DashboardService:
    """Manages dashboards, their widgets, and public-link sharing."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- dashboards --------------------------------------------------------
    async def create(
        self,
        organization_id: UUID,
        created_by_id: UUID,
        data: DashboardCreateRequest,
    ) -> Dashboard:
        dashboard = Dashboard(
            name=data.name,
            description=data.description,
            created_by_id=created_by_id,
        )
        await DashboardRepository(self.session, organization_id).add(dashboard)
        await self.session.commit()
        return await self.get(organization_id, dashboard.id)

    async def list_for_org(
        self, organization_id: UUID
    ) -> Sequence[Dashboard]:
        return await DashboardRepository(
            self.session, organization_id
        ).list_ordered()

    async def get(
        self, organization_id: UUID, dashboard_id: UUID
    ) -> Dashboard:
        dashboard = await DashboardRepository(
            self.session, organization_id
        ).get_with_widgets(dashboard_id)
        if dashboard is None:
            raise NotFoundError("Dashboard not found.")
        return dashboard

    async def update(
        self,
        organization_id: UUID,
        dashboard_id: UUID,
        data: DashboardUpdateRequest,
    ) -> Dashboard:
        dashboard = await self.get(organization_id, dashboard_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(dashboard, key, value)
        await self.session.commit()
        return await self.get(organization_id, dashboard_id)

    async def delete(
        self, organization_id: UUID, dashboard_id: UUID
    ) -> None:
        dashboard = await self.get(organization_id, dashboard_id)
        dashboard.deleted_at = datetime.now(UTC)
        await self.session.commit()

    async def set_sharing(
        self, organization_id: UUID, dashboard_id: UUID, public: bool
    ) -> Dashboard:
        """Enable or disable the dashboard's public read-only link."""
        dashboard = await self.get(organization_id, dashboard_id)
        if public and dashboard.public_token is None:
            dashboard.public_token = generate_opaque_token()
        elif not public:
            dashboard.public_token = None
        await self.session.commit()
        return await self.get(organization_id, dashboard_id)

    async def get_public(self, token: str) -> Dashboard:
        """Resolve a publicly-shared dashboard by its token."""
        dashboard = await find_dashboard_by_public_token(self.session, token)
        if dashboard is None:
            raise NotFoundError("Dashboard not found.")
        return dashboard

    # --- widgets -----------------------------------------------------------
    async def add_widget(
        self, organization_id: UUID, data: WidgetCreateRequest
    ) -> Widget:
        # Confirms the dashboard exists in this organization.
        await self.get(organization_id, data.dashboard_id)
        if data.saved_query_id is not None:
            await self._require_saved_query(
                organization_id, data.saved_query_id
            )
        widget = Widget(
            dashboard_id=data.dashboard_id,
            saved_query_id=data.saved_query_id,
            type=data.type,
            title=data.title,
            config=data.config,
            position=data.position,
        )
        await WidgetRepository(self.session, organization_id).add(widget)
        await self.session.commit()
        return widget

    async def get_widget(
        self, organization_id: UUID, widget_id: UUID
    ) -> Widget:
        widget = await WidgetRepository(self.session, organization_id).get(
            widget_id
        )
        if widget is None:
            raise NotFoundError("Widget not found.")
        return widget

    async def update_widget(
        self,
        organization_id: UUID,
        widget_id: UUID,
        data: WidgetUpdateRequest,
    ) -> Widget:
        widget = await self.get_widget(organization_id, widget_id)
        fields = data.model_dump(exclude_unset=True)
        if fields.get("saved_query_id") is not None:
            await self._require_saved_query(
                organization_id, fields["saved_query_id"]
            )
        for key, value in fields.items():
            setattr(widget, key, value)
        await self.session.commit()
        return widget

    async def delete_widget(
        self, organization_id: UUID, widget_id: UUID
    ) -> None:
        widget = await self.get_widget(organization_id, widget_id)
        await WidgetRepository(self.session, organization_id).delete(widget)
        await self.session.commit()

    async def run_widget(
        self,
        organization_id: UUID,
        widget_id: UUID,
        time_range_override: TimeRange | None = None,
    ) -> QueryResult:
        """Run the query behind a widget and return its data."""
        widget = await self.get_widget(organization_id, widget_id)
        return await self._run_widget(
            organization_id, widget, time_range_override
        )

    async def run_public_widget(
        self, token: str, widget_id: UUID
    ) -> QueryResult:
        """Run a widget's query via the dashboard's public link."""
        dashboard = await self.get_public(token)
        widget = next(
            (w for w in dashboard.widgets if w.id == widget_id), None
        )
        if widget is None:
            raise NotFoundError("Widget not found on this dashboard.")
        return await self._run_widget(dashboard.organization_id, widget, None)

    async def _run_widget(
        self,
        organization_id: UUID,
        widget: Widget,
        time_range_override: TimeRange | None,
    ) -> QueryResult:
        if widget.saved_query_id is None:
            raise ValidationError("This widget has no saved query bound to it.")
        saved = await SavedQueryRepository(self.session, organization_id).get(
            widget.saved_query_id
        )
        if saved is None:
            raise NotFoundError("The widget's saved query no longer exists.")
        spec = apply_time_range(
            QuerySpec.model_validate(saved.spec), time_range_override
        )
        return await QueryEngine(self.session).run(organization_id, spec)

    async def _require_saved_query(
        self, organization_id: UUID, saved_query_id: UUID
    ) -> None:
        saved = await SavedQueryRepository(self.session, organization_id).get(
            saved_query_id
        )
        if saved is None:
            raise NotFoundError("Saved query not found.")
