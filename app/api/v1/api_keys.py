"""API key management routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import DbSession, RequestContext, require_role
from app.models.api_key import ApiKey
from app.models.membership import Role
from app.schemas.api_key import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
)
from app.services.api_key import ApiKeyService

router = APIRouter(prefix="/api-keys", tags=["api-keys"])

AdminContext = Annotated[RequestContext, Depends(require_role(Role.ADMIN))]


def _created_response(api_key: ApiKey, full_key: str) -> ApiKeyCreatedResponse:
    """Build the one-time response that includes the full secret key."""
    return ApiKeyCreatedResponse(
        id=api_key.id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at,
        revoked_at=api_key.revoked_at,
        created_at=api_key.created_at,
        key=full_key,
    )


@router.post(
    "", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED
)
async def create_api_key(
    data: ApiKeyCreateRequest, session: DbSession, context: AdminContext
) -> ApiKeyCreatedResponse:
    """Generate a new ingestion API key (Admin or Owner only)."""
    api_key, full_key = await ApiKeyService(session).create(
        context.organization_id, data.name, context.user.id
    )
    return _created_response(api_key, full_key)


@router.get("", response_model=list[ApiKeyResponse])
async def list_api_keys(
    session: DbSession, context: AdminContext
) -> list[ApiKeyResponse]:
    """List the organization's API keys (Admin or Owner only)."""
    keys = await ApiKeyService(session).list_for_org(context.organization_id)
    return [ApiKeyResponse.model_validate(key) for key in keys]


@router.delete("/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    api_key_id: UUID, session: DbSession, context: AdminContext
) -> None:
    """Revoke an API key (Admin or Owner only)."""
    await ApiKeyService(session).revoke(context.organization_id, api_key_id)


@router.post("/{api_key_id}/rotate", response_model=ApiKeyCreatedResponse)
async def rotate_api_key(
    api_key_id: UUID, session: DbSession, context: AdminContext
) -> ApiKeyCreatedResponse:
    """Revoke a key and issue a replacement with the same name (Admin+)."""
    api_key, full_key = await ApiKeyService(session).rotate(
        context.organization_id, api_key_id, context.user.id
    )
    return _created_response(api_key, full_key)
