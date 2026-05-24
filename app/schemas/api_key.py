"""API key request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ApiKeyCreateRequest(BaseModel):
    """Payload for minting a new API key."""

    name: str = Field(min_length=1, max_length=255)


class ApiKeyResponse(BaseModel):
    """Public representation of an API key (never includes the secret)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    key_prefix: str
    is_active: bool
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyResponse):
    """Returned once, at creation/rotation, carrying the full secret key."""

    key: str
