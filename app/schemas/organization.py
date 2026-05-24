"""Organization request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OrganizationResponse(BaseModel):
    """Public representation of an organization."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    created_at: datetime


class OrganizationUpdate(BaseModel):
    """Editable organization fields (the slug is immutable once assigned)."""

    name: str = Field(min_length=1, max_length=255)
