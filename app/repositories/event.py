"""Event repository (read path).

Events are written by the Celery ingestion worker over a synchronous session;
this async repository serves the read side — the event stream / tail API.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select

from app.models.event import Event
from app.repositories.base import OrgScopedRepository


class EventRepository(OrgScopedRepository[Event]):
    """Organization-scoped read access for events."""

    model = Event

    async def list_recent(
        self,
        *,
        limit: int,
        event_name: str | None = None,
        distinct_id: str | None = None,
        source_id: UUID | None = None,
    ) -> Sequence[Event]:
        """Return the most recent events, newest first, with optional filters."""
        stmt = self.scoped_select()
        if event_name is not None:
            stmt = stmt.where(Event.event_name == event_name)
        if distinct_id is not None:
            stmt = stmt.where(Event.distinct_id == distinct_id)
        if source_id is not None:
            stmt = stmt.where(Event.source_id == source_id)
        stmt = stmt.order_by(Event.timestamp.desc()).limit(limit)
        result = await self.session.scalars(stmt)
        return result.all()

    async def count(self) -> int:
        """Total event count for the organization."""
        stmt = (
            select(func.count())
            .select_from(Event)
            .where(Event.organization_id == self.organization_id)
        )
        return await self.session.scalar(stmt) or 0
