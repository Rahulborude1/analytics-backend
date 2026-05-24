"""Celery task: keep the events table's monthly partitions provisioned.

Intended to run on a schedule (Celery Beat) so a partition always exists
before data for that month arrives. Safe to run anytime — it is idempotent.
"""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import text

from app.core.database import sync_session
from app.core.logging import get_logger
from app.tasks.celery_app import celery_app

log = get_logger("app.tasks.partitions")


def _month_bounds(year: int, month: int) -> tuple[str, str]:
    """Return the [start, end) ISO dates spanning the given month."""
    start = date(year, month, 1)
    end = date(year + month // 12, month % 12 + 1, 1)
    return start.isoformat(), end.isoformat()


@celery_app.task(name="ingestion.ensure_event_partitions")
def ensure_event_partitions(months_ahead: int = 3) -> dict[str, Any]:
    """Create monthly `events` partitions for the current and upcoming months."""
    now = datetime.now(UTC)
    ensured: list[str] = []
    with sync_session() as session:
        for offset in range(months_ahead + 1):
            month_index = now.month - 1 + offset
            year = now.year + month_index // 12
            month = month_index % 12 + 1
            start, end = _month_bounds(year, month)
            partition = f"events_{year}_{month:02d}"
            session.execute(
                text(
                    f"CREATE TABLE IF NOT EXISTS {partition} "
                    f"PARTITION OF events "
                    f"FOR VALUES FROM ('{start}') TO ('{end}')"
                )
            )
            ensured.append(partition)
    log.info("event_partitions_ensured", partitions=ensured)
    return {"ensured": ensured}
