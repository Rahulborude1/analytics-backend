"""Organization repository."""

from sqlalchemy import select

from app.models.organization import Organization
from app.repositories.base import BaseRepository


class OrganizationRepository(BaseRepository[Organization]):
    """Data access for organizations (the tenant entity itself)."""

    model = Organization

    async def get_by_slug(self, slug: str) -> Organization | None:
        """Find an organization by slug.

        Not filtered by `deleted_at`: a soft-deleted organization still holds
        its slug in the unique index, so this is used to test slug availability.
        """
        stmt = select(Organization).where(Organization.slug == slug)
        return await self.session.scalar(stmt)
