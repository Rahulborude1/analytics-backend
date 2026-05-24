"""Widget request/response schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.widget import WidgetType


class WidgetCreateRequest(BaseModel):
    """Payload for adding a widget to a dashboard."""

    dashboard_id: UUID
    saved_query_id: UUID | None = None
    type: WidgetType
    title: str = Field(min_length=1, max_length=255)
    config: dict[str, Any] = Field(default_factory=dict)
    position: dict[str, Any] = Field(default_factory=dict)


class WidgetUpdateRequest(BaseModel):
    """Partial update for a widget (only provided fields change)."""

    saved_query_id: UUID | None = None
    type: WidgetType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    config: dict[str, Any] | None = None
    position: dict[str, Any] | None = None


class WidgetResponse(BaseModel):
    """Public representation of a widget."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dashboard_id: UUID
    saved_query_id: UUID | None
    type: WidgetType
    title: str
    config: dict[str, Any]
    position: dict[str, Any]
    created_at: datetime
