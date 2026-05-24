"""Authentication routes: signup, login, token refresh, logout, and `me`."""

from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentContext, DbSession
from app.api.v1.auth_helpers import (
    REFRESH_TOKEN_COOKIE,
    build_auth_response,
    clear_refresh_cookie,
    set_refresh_cookie,
)
from app.core.exceptions import AuthenticationError
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MeResponse,
    SignupRequest,
    TokenResponse,
)
from app.schemas.organization import OrganizationResponse
from app.schemas.user import UserResponse
from app.services.auth import AuthService
from app.services.organization import OrganizationService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def signup(
    data: SignupRequest, response: Response, session: DbSession
) -> AuthResponse:
    """Register a new account and its organization, then start a session."""
    result = await AuthService(session).signup(data)
    set_refresh_cookie(response, result.refresh_token)
    return build_auth_response(result)


@router.post("/login", response_model=AuthResponse)
async def login(
    data: LoginRequest, response: Response, session: DbSession
) -> AuthResponse:
    """Authenticate with email and password."""
    result = await AuthService(session).login(data)
    set_refresh_cookie(response, result.refresh_token)
    return build_auth_response(result)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request, response: Response, session: DbSession
) -> TokenResponse:
    """Exchange the refresh-token cookie for a new access token (rotating it)."""
    raw_token = request.cookies.get(REFRESH_TOKEN_COOKIE)
    if not raw_token:
        raise AuthenticationError("Missing refresh token.")
    result = await AuthService(session).refresh(raw_token)
    set_refresh_cookie(response, result.refresh_token)
    return TokenResponse(
        access_token=result.access_token, expires_in=result.expires_in
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, session: DbSession
) -> None:
    """Revoke the current refresh token and clear its cookie."""
    raw_token = request.cookies.get(REFRESH_TOKEN_COOKIE)
    if raw_token:
        await AuthService(session).logout(raw_token)
    clear_refresh_cookie(response)


@router.get("/me", response_model=MeResponse)
async def me(context: CurrentContext, session: DbSession) -> MeResponse:
    """Return the current user, active organization, and role."""
    organization = await OrganizationService(session).get(
        context.organization_id
    )
    return MeResponse(
        user=UserResponse.model_validate(context.user),
        organization=OrganizationResponse.model_validate(organization),
        role=context.role,
    )
