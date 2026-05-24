"""ORM models.

Importing every model here ensures they are all registered on
`Base.metadata` whenever the package is imported — which Alembic autogenerate
and the test-suite's `create_all` both depend on.
"""

from app.models.api_key import ApiKey
from app.models.base import Base
from app.models.dashboard import Dashboard
from app.models.event import Event
from app.models.invitation import Invitation, InvitationStatus
from app.models.membership import Membership, Role
from app.models.organization import Organization
from app.models.refresh_token import RefreshToken
from app.models.saved_query import SavedQuery
from app.models.source import Source, SourceType
from app.models.user import User
from app.models.widget import Widget, WidgetType

__all__ = [
    "ApiKey",
    "Base",
    "Dashboard",
    "Event",
    "Invitation",
    "InvitationStatus",
    "Membership",
    "Organization",
    "RefreshToken",
    "Role",
    "SavedQuery",
    "Source",
    "SourceType",
    "User",
    "Widget",
    "WidgetType",
]
