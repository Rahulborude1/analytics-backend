"""Data source request/response schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.source import SourceType


class SourceCreateRequest(BaseModel):
    """Payload for creating an ingestion source."""

    name: str = Field(min_length=1, max_length=255)
    type: SourceType
    config: dict[str, Any] = Field(default_factory=dict)


class SourceUpdateRequest(BaseModel):
    """Partial update for a source (only provided fields change)."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    config: dict[str, Any] | None = None


class SourceResponse(BaseModel):
    """Public representation of a source.

    `webhook_url` is populated only for webhook-type sources.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    type: SourceType
    config: dict[str, Any]
    is_active: bool
    webhook_url: str | None
    created_at: datetime
