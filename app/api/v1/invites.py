"""Invitation routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import DbSession, RequestContext, require_role
from app.api.v1.auth_helpers import build_auth_response, set_refresh_cookie
from app.models.membership import Role
from app.schemas.auth import AuthResponse
from app.schemas.invitation import (
    AcceptInvitationRequest,
    InvitationCreatedResponse,
    InvitationCreateRequest,
    InvitationResponse,
)
from app.services.invitation import InvitationService

router = APIRouter(prefix="/invites", tags=["invites"])


@router.post(
    "",
    response_model=InvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    data: InvitationCreateRequest,
    session: DbSession,
    context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))],
) -> InvitationCreatedResponse:
    """Invite someone to the organization (Admin or Owner only).

    The raw invite token is returned exactly once, in this response.
    """
    invitation, raw_token = await InvitationService(session).create(
        context.organization_id, context.user, context.role, data
    )
    return InvitationCreatedResponse(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
        token=raw_token,
    )


@router.get("", response_model=list[InvitationResponse])
async def list_invitations(
    session: DbSession,
    context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))],
) -> list[InvitationResponse]:
    """List the organization's invitations (Admin or Owner only)."""
    invitations = await InvitationService(session).list_for_org(
        context.organization_id
    )
    return [InvitationResponse.model_validate(inv) for inv in invitations]


@router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invitation_id: UUID,
    session: DbSession,
    context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))],
) -> None:
    """Revoke a pending invitation (Admin or Owner only)."""
    await InvitationService(session).revoke(
        context.organization_id, invitation_id
    )


@router.post("/accept", response_model=AuthResponse)
async def accept_invitation(
    data: AcceptInvitationRequest, response: Response, session: DbSession
) -> AuthResponse:
    """Accept an invitation: create the invitee's account and sign them in.

    Public endpoint — the invite token is the credential.
    """
    result = await InvitationService(session).accept(data)
    set_refresh_cookie(response, result.refresh_token)
    return build_auth_response(result)
