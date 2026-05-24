"""Celery task: persist ingested event batches.

The ingestion API validates and enqueues; this task does the durable write.
It runs in the Celery worker over a synchronous SQLAlchemy session, separate
from the API's async engine.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import insert
from sqlalchemy.exc import OperationalError

from app.core.database import sync_session
from app.core.logging import get_logger
from app.models.event import Event
from app.tasks.celery_app import celery_app

log = get_logger("app.tasks.ingestion")


def normalize_event(organization_id: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Turn a validated event payload into an `events` row, filling defaults.

    A missing `timestamp` defaults to the receipt time; a naive timestamp is
    assumed to be UTC.
    """
    received_at = datetime.now(UTC)
    raw_timestamp = raw.get("timestamp")
    if raw_timestamp:
        timestamp = datetime.fromisoformat(raw_timestamp)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
    else:
        timestamp = received_at

    raw_source_id = raw.get("source_id")
    return {
        "id": uuid.uuid4(),
        "organization_id": uuid.UUID(organization_id),
        "source_id": uuid.UUID(raw_source_id) if raw_source_id else None,
        "event_name": raw["event_name"],
        "distinct_id": raw.get("distinct_id"),
        "timestamp": timestamp,
        "properties": raw.get("properties") or {},
        "ingested_at": received_at,
    }


@celery_app.task(
    bind=True,
    name="ingestion.process_event_batch",
    max_retries=3,
    default_retry_delay=10,
    acks_late=True,
)
def process_event_batch(
    self: Any, organization_id: str, events: list[dict[str, Any]]
) -> dict[str, Any]:
    """Normalize and bulk-insert a batch of events.

    Retries with backoff on transient database errors; a batch that still
    fails after the final retry is logged as a dead letter for inspection.
    """
    rows = [normalize_event(organization_id, event) for event in events]
    try:
        with sync_session() as session:
            session.execute(insert(Event), rows)
    except OperationalError as exc:
        log.warning(
            "event_batch_retry",
            organization_id=organization_id,
            batch_size=len(rows),
            attempt=self.request.retries + 1,
        )
        raise self.retry(exc=exc) from exc
    except Exception:
        log.error(
            "event_batch_dead_letter",
            organization_id=organization_id,
            batch_size=len(rows),
            exc_info=True,
        )
        raise

    log.info(
        "event_batch_ingested",
        organization_id=organization_id,
        inserted=len(rows),
    )
    return {"inserted": len(rows)}
