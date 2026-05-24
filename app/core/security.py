"""Security primitives: password hashing, JWT access tokens, opaque tokens.

This module is pure and stateless — no database, no request context — so it is
safe to use from services, dependencies, and Celery tasks alike.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

_settings = get_settings()
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Marks the JWT as an access token; refresh tokens are opaque, not JWTs.
_ACCESS_TOKEN_TYPE = "access"


# --- Password hashing -------------------------------------------------------
def hash_password(plain_password: str) -> str:
    """Return a bcrypt hash of the given password."""
    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return True if the plain password matches the stored hash."""
    return _pwd_context.verify(plain_password, hashed_password)


# --- JWT access tokens ------------------------------------------------------
def create_access_token(*, user_id: UUID, organization_id: UUID, role: str) -> str:
    """Create a signed, short-lived access token.

    The token carries the active organization and role so authorization checks
    need no database lookup on the request hot path.
    """
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=_settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org_id": str(organization_id),
        "role": role,
        "type": _ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": expires_at,
    }
    return jwt.encode(
        payload, _settings.jwt_secret_key, algorithm=_settings.jwt_algorithm
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an access token, or raise `AuthenticationError`."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            _settings.jwt_secret_key,
            algorithms=[_settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired access token.") from exc

    if payload.get("type") != _ACCESS_TOKEN_TYPE:
        raise AuthenticationError("Wrong token type.")
    return payload


# --- Opaque tokens (refresh tokens, invitation tokens, webhook tokens) ------
def generate_opaque_token() -> str:
    """Generate a high-entropy URL-safe token for refresh tokens / invites."""
    return secrets.token_urlsafe(48)


def hash_opaque_token(token: str) -> str:
    """Return a SHA-256 hex digest for storing an opaque token at rest.

    Opaque tokens are high-entropy random values, so a fast deterministic hash
    is the right choice: it is not guessable, and equality lookups stay simple.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- API keys ---------------------------------------------------------------
API_KEY_PREFIX = "ak_live_"


def generate_api_key() -> tuple[str, str, str]:
    """Mint a new API key.

    Returns ``(full_key, display_prefix, key_hash)``. Only the hash is stored;
    the full key is shown to the caller exactly once. The display prefix is
    kept in clear text so a key can be identified in listings.
    """
    full_key = API_KEY_PREFIX + secrets.token_urlsafe(32)
    display_prefix = full_key[:16]
    return full_key, display_prefix, hash_opaque_token(full_key)
