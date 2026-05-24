"""Application exception hierarchy.

Every expected error raised inside a service or repository should be an
`AppException` subclass. The centralized handlers registered in `app.main`
translate these into a consistent JSON error envelope, so routers never need
their own try/except blocks.
"""

from typing import Any


class AppException(Exception):
    """Base class for all expected, handled application errors.

    Attributes:
        status_code: HTTP status the centralized handler should return.
        error_code:  Stable machine-readable identifier for clients.
        message:     Human-readable description (safe to expose to clients).
        details:     Optional structured context about the error.
    """

    status_code: int = 500
    error_code: str = "internal_error"
    message: str = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
        error_code: str | None = None,
    ) -> None:
        self.message = message or self.message
        self.details = details or {}
        if error_code is not None:
            self.error_code = error_code
        super().__init__(self.message)


class NotFoundError(AppException):
    status_code = 404
    error_code = "not_found"
    message = "The requested resource was not found."


class ConflictError(AppException):
    status_code = 409
    error_code = "conflict"
    message = "The request conflicts with the current state of the resource."


class AuthenticationError(AppException):
    status_code = 401
    error_code = "authentication_failed"
    message = "Authentication failed."


class PermissionDeniedError(AppException):
    status_code = 403
    error_code = "permission_denied"
    message = "You do not have permission to perform this action."


class ValidationError(AppException):
    status_code = 422
    error_code = "validation_error"
    message = "The request payload is invalid."


class RateLimitError(AppException):
    status_code = 429
    error_code = "rate_limit_exceeded"
    message = "Rate limit exceeded. Please retry later."
