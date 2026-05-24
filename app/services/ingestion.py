"""Ingestion service.

Validates incoming event payloads and hands them to Celery for durable,
asynchronous processing. The service never writes events itself — that is the
worker's job — it owns validation and enqueueing.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from celery.result import AsyncResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.event import Event
from app.models.source import Source
from app.repositories.event import EventRepository
from app.repositories.source import (
    SourceRepository,
    find_source_by_webhook_token,
)
from app.schemas.event import EventIn
from app.tasks.celery_app import celery_app
from app.tasks.csv_import import import_csv
from app.tasks.ingestion import process_event_batch


class IngestionService:
    """Validates and enqueues events; reads back the stored event stream."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ingest(
        self, organization_id: UUID, events: Sequence[EventIn]
    ) -> int:
        """Validate API-submitted events and queue them for processing."""
        await self._validate_source_ids(organization_id, events)
        payload = [self._serialize(event) for event in events]
        process_event_batch.delay(str(organization_id), payload)
        return len(payload)

    async def ingest_via_webhook(
        self, webhook_token: str, events: Sequence[EventIn]
    ) -> int:
        """Queue events received at a source's public webhook URL."""
        source = await find_source_by_webhook_token(
            self.session, webhook_token
        )
        if source is None or not source.is_active:
            raise NotFoundError("Webhook source not found or inactive.")
        payload = [
            self._serialize(event, source_id=source.id) for event in events
        ]
        process_event_batch.delay(str(source.organization_id), payload)
        return len(payload)

    async def import_csv_file(
        self,
        organization_id: UUID,
        source_id: UUID | None,
        csv_text: str,
    ) -> str:
        """Queue a CSV file for import; returns the tracking task id."""
        if source_id is not None:
            await self._require_source(organization_id, source_id)
        task = import_csv.delay(
            str(organization_id),
            str(source_id) if source_id else None,
            csv_text,
        )
        return task.id

    def get_import_status(self, task_id: str) -> dict[str, Any]:
        """Look up the state (and result, when finished) of a CSV import."""
        result = AsyncResult(task_id, app=celery_app)
        return {
            "task_id": task_id,
            "state": result.state,
            "result": result.result if result.state == "SUCCESS" else None,
        }

    async def list_events(
        self,
        organization_id: UUID,
        *,
        limit: int,
        event_name: str | None = None,
        distinct_id: str | None = None,
        source_id: UUID | None = None,
    ) -> Sequence[Event]:
        """Return the most recent events for an organization."""
        return await EventRepository(
            self.session, organization_id
        ).list_recent(
            limit=limit,
            event_name=event_name,
            distinct_id=distinct_id,
            source_id=source_id,
        )

    async def _validate_source_ids(
        self, organization_id: UUID, events: Sequence[EventIn]
    ) -> None:
        for source_id in {e.source_id for e in events if e.source_id}:
            await self._require_source(organization_id, source_id)

    async def _require_source(
        self, organization_id: UUID, source_id: UUID
    ) -> Source:
        source = await SourceRepository(self.session, organization_id).get(
            source_id
        )
        if source is None:
            raise NotFoundError(
                f"Source {source_id} does not exist in this organization."
            )
        return source

    @staticmethod
    def _serialize(
        event: EventIn, *, source_id: UUID | None = None
    ) -> dict[str, Any]:
        """Convert an event to a JSON-safe dict for the Celery message."""
        data: dict[str, Any] = event.model_dump(mode="json")
        if source_id is not None:
            data["source_id"] = str(source_id)
        return data
