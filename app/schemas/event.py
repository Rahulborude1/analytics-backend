"""Event ingestion and read schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# A single batch may not exceed this many events.
MAX_BATCH_SIZE = 1000


class EventIn(BaseModel):
    """One event submitted for ingestion.

    `timestamp` is optional — if omitted, the ingestion worker stamps it with
    the receipt time. `source_id`, if given, must belong to the caller's
    organization.
    """

    event_name: str = Field(min_length=1, max_length=255)
    distinct_id: str | None = Field(default=None, max_length=255)
    timestamp: datetime | None = None
    properties: dict[str, Any] = Field(default_factory=dict)
    source_id: UUID | None = None


class EventBatchIn(BaseModel):
    """A batch of events submitted in one request."""

    events: list[EventIn] = Field(min_length=1, max_length=MAX_BATCH_SIZE)


class IngestAccepted(BaseModel):
    """Acknowledges that events were validated and queued for processing."""

    status: str = "accepted"
    accepted: int


class CsvImportAccepted(BaseModel):
    """Acknowledges that a CSV upload was queued; `task_id` tracks progress."""

    status: str = "accepted"
    task_id: str


class CsvImportStatus(BaseModel):
    """Progress/outcome of a CSV import task."""

    task_id: str
    state: str
    result: dict[str, Any] | None = None


class EventResponse(BaseModel):
    """A stored event, as returned by the read API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    source_id: UUID | None
    event_name: str
    distinct_id: str | None
    timestamp: datetime
    properties: dict[str, Any]
    ingested_at: datetime
