"""Invitation request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.invitation import InvitationStatus
from app.models.membership import Role


class InvitationCreateRequest(BaseModel):
    """Payload for inviting someone to the current organization."""

    email: EmailStr
    role: Role = Role.VIEWER


class InvitationResponse(BaseModel):
    """Public representation of an invitation (never includes the raw token)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: Role
    status: InvitationStatus
    expires_at: datetime
    created_at: datetime


class InvitationCreatedResponse(InvitationResponse):
    """Returned once, at creation time, carrying the raw invite token."""

    token: str


class AcceptInvitationRequest(BaseModel):
    """Payload for accepting an invitation and creating the invitee's account."""

    token: str = Field(min_length=1)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=255)
