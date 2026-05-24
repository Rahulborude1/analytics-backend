"""Shared FastAPI dependencies.

Reusable `Annotated` aliases keep route signatures concise and centralize the
dependency wiring: `DbSession` for a request-scoped session, `CurrentContext`
for a JWT-authenticated user, `ApiKeyAuth` for API-key-authenticated ingestion,
and `require_role` for role-gated endpoints.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token, hash_opaque_token
from app.models.membership import Role
from app.models.user import User
from app.repositories.api_key import find_api_key_by_hash
from app.repositories.user import UserRepository

# Inject a request-scoped async DB session: `session: DbSession`.
DbSession = Annotated[AsyncSession, Depends(get_db)]

_bearer_scheme = HTTPBearer(auto_error=False)


# --- JWT (user) authentication ---------------------------------------------
@dataclass(frozen=True)
class RequestContext:
    """The authenticated caller: their user, active organization, and role."""

    user: User
    organization_id: UUID
    role: Role


async def get_current_context(
    session: DbSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
) -> RequestContext:
    """Resolve the caller from the bearer access token.

    Organization and role come from the verified JWT claims, so authorization
    needs no database round-trip on the request hot path. The user row is still
    loaded to confirm the account remains active.
    """
    if credentials is None:
        raise AuthenticationError("Missing bearer token.")

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = UUID(payload["sub"])
        organization_id = UUID(payload["org_id"])
        role = Role(payload["role"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Malformed access token.") from exc

    user = await UserRepository(session).get(user_id)
    if user is None or not user.is_active or user.is_deleted:
        raise AuthenticationError("This account is unavailable.")

    return RequestContext(
        user=user, organization_id=organization_id, role=role
    )


# Inject the authenticated caller: `context: CurrentContext`.
CurrentContext = Annotated[RequestContext, Depends(get_current_context)]


def require_role(
    minimum: Role,
) -> Callable[..., Awaitable[RequestContext]]:
    """Build a dependency that requires at least the given role.

    Usage::

        context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))]
    """

    async def dependency(context: CurrentContext) -> RequestContext:
        if not context.role.can_act_as(minimum):
            raise PermissionDeniedError(
                f"This action requires the '{minimum.value}' role or higher."
            )
        return context

    return dependency


# --- API key authentication (event ingestion) ------------------------------
@dataclass(frozen=True)
class ApiKeyContext:
    """The organization resolved from a valid ingestion API key."""

    organization_id: UUID
    api_key_id: UUID


async def get_api_key_context(
    session: DbSession,
    x_api_key: Annotated[str | None, Header()] = None,
) -> ApiKeyContext:
    """Authenticate an ingestion request via its `X-API-Key` header."""
    if not x_api_key:
        raise AuthenticationError("Missing API key.")

    api_key = await find_api_key_by_hash(session, hash_opaque_token(x_api_key))
    if api_key is None or api_key.revoked_at is not None:
        raise AuthenticationError("Invalid or revoked API key.")

    api_key.last_used_at = datetime.now(UTC)
    await session.commit()
    return ApiKeyContext(
        organization_id=api_key.organization_id, api_key_id=api_key.id
    )


# Inject the API-key-authenticated organization: `api_key: ApiKeyAuth`.
ApiKeyAuth = Annotated[ApiKeyContext, Depends(get_api_key_context)]
