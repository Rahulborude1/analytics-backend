"""Membership (team member) request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.membership import Role


class MemberResponse(BaseModel):
    """A team member: the membership plus the joined user's identity fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    email: str
    full_name: str
    role: Role
    created_at: datetime


class RoleUpdateRequest(BaseModel):
    """Payload for changing a member's role."""

    role: Role
