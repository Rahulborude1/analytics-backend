"""Saved query request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.query import QuerySpec


class SavedQueryCreateRequest(BaseModel):
    """Payload for saving a query."""

    name: str = Field(min_length=1, max_length=255)
    spec: QuerySpec


class SavedQueryUpdateRequest(BaseModel):
    """Partial update for a saved query."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    spec: QuerySpec | None = None


class SavedQueryResponse(BaseModel):
    """Public representation of a saved query."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    spec: QuerySpec
    created_at: datetime
