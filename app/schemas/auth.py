"""Authentication request/response schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.membership import Role
from app.schemas.organization import OrganizationResponse
from app.schemas.user import UserResponse


class SignupRequest(BaseModel):
    """Payload for creating a new account and its first organization."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=255)
    organization_name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    """Email + password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    """Access token returned in the response body (refresh token is a cookie)."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int  # access token lifetime, in seconds


class AuthResponse(TokenResponse):
    """Token plus the authenticated user, organization, and role."""

    model_config = ConfigDict(from_attributes=True)

    user: UserResponse
    organization: OrganizationResponse
    role: Role


class MeResponse(BaseModel):
    """The current session: user, active organization, and role."""

    user: UserResponse
    organization: OrganizationResponse
    role: Role
