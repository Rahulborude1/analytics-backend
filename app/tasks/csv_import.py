"""Celery task: import events from an uploaded CSV file.

CSV format: a header row is required. `event_name` is mandatory; `timestamp`
and `distinct_id` are optional reserved columns. Every other column becomes a
key in the event's `properties`.
"""

import csv
import io
from typing import Any

from sqlalchemy import insert

from app.core.database import sync_session
from app.core.logging import get_logger
from app.models.event import Event
from app.tasks.celery_app import celery_app
from app.tasks.ingestion import normalize_event

log = get_logger("app.tasks.csv_import")

_RESERVED_COLUMNS = {"event_name", "distinct_id", "timestamp"}
_MAX_REPORTED_ERRORS = 50


def _row_to_payload(raw: dict[str, str]) -> dict[str, Any]:
    """Map one CSV row to an event payload, or raise ValueError if invalid."""
    event_name = (raw.get("event_name") or "").strip()
    if not event_name:
        raise ValueError("missing required value for column 'event_name'")
    properties = {
        key: value
        for key, value in raw.items()
        if key and key not in _RESERVED_COLUMNS and value not in (None, "")
    }
    return {
        "event_name": event_name,
        "distinct_id": (raw.get("distinct_id") or "").strip() or None,
        "timestamp": (raw.get("timestamp") or "").strip() or None,
        "properties": properties,
        "source_id": None,
    }


@celery_app.task(name="ingestion.import_csv")
def import_csv(
    organization_id: str, source_id: str | None, csv_text: str
) -> dict[str, Any]:
    """Parse a CSV, validate every row, bulk-insert the valid events.

    Returns a summary including per-row errors, so a partially-bad file still
    imports its good rows and reports the rest.
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    total = 0

    for line_number, raw in enumerate(reader, start=2):  # row 1 is the header
        total += 1
        try:
            payload = _row_to_payload(raw)
            payload["source_id"] = source_id
            rows.append(normalize_event(organization_id, payload))
        except (ValueError, KeyError) as exc:
            errors.append({"row": line_number, "error": str(exc)})

    if rows:
        with sync_session() as session:
            session.execute(insert(Event), rows)

    summary: dict[str, Any] = {
        "total": total,
        "inserted": len(rows),
        "failed": len(errors),
        "errors": errors[:_MAX_REPORTED_ERRORS],
    }
    log.info(
        "csv_import_complete",
        organization_id=organization_id,
        total=total,
        inserted=len(rows),
        failed=len(errors),
    )
    return summary
