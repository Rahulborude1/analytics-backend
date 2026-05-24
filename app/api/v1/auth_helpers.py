"""Shared helpers for the authentication-related routers.

Both the auth router and the invitation router need to set the refresh-token
cookie and shape an `AuthResponse`, so that logic lives here in one place.
"""

from fastapi import Response

from app.core.config import get_settings
from app.schemas.auth import AuthResponse
from app.schemas.organization import OrganizationResponse
from app.schemas.user import UserResponse
from app.services.auth import AuthResult

REFRESH_TOKEN_COOKIE = "refresh_token"

_settings = get_settings()


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Attach the refresh token as an HTTP-only cookie.

    In production the frontend (e.g. *.vercel.app) and API (e.g. *.onrender.com)
    sit on different sites, so the cookie needs `SameSite=None; Secure` to ride
    along on cross-site fetches. Locally everything is on `localhost`, so
    `SameSite=Lax` (without Secure) is fine and works over plain HTTP.
    """
    is_prod = _settings.is_production
    response.set_cookie(
        key=REFRESH_TOKEN_COOKIE,
        value=refresh_token,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        max_age=_settings.refresh_token_expire_days * 24 * 3600,
        path="/",
    )


def clear_refresh_cookie(response: Response) -> None:
    """Remove the refresh-token cookie."""
    response.delete_cookie(REFRESH_TOKEN_COOKIE, path="/")


def build_auth_response(result: AuthResult) -> AuthResponse:
    """Map a service-layer `AuthResult` onto the API `AuthResponse` schema."""
    return AuthResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
        user=UserResponse.model_validate(result.user),
        organization=OrganizationResponse.model_validate(result.organization),
        role=result.role,
    )
