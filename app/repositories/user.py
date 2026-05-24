"""User repository."""

from sqlalchemy import select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Data access for user accounts (identity is not organization-scoped)."""

    model = User

    async def get_by_email(self, email: str) -> User | None:
        """Find an active (non-deleted) user by email, case-insensitively."""
        stmt = select(User).where(
            User.email == email.lower(),
            User.deleted_at.is_(None),
        )
        return await self.session.scalar(stmt)
