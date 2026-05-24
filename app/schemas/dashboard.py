"""Dashboard request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.widget import WidgetResponse


class DashboardCreateRequest(BaseModel):
    """Payload for creating a dashboard."""

    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)


class DashboardUpdateRequest(BaseModel):
    """Partial update for a dashboard (only provided fields change)."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)


class DashboardShareRequest(BaseModel):
    """Toggle public sharing for a dashboard."""

    public: bool


class DashboardSummary(BaseModel):
    """A dashboard without its widgets — used by list endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    is_public: bool
    public_token: str | None
    created_at: datetime


class DashboardResponse(DashboardSummary):
    """A dashboard together with its widgets."""

    widgets: list[WidgetResponse]


class PublicDashboardResponse(BaseModel):
    """Read-only public view of a shared dashboard (no secret token exposed)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    widgets: list[WidgetResponse]
