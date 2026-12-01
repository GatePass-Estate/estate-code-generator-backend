import logging

from app.core.config import settings
from app.libs.http_handler import AsyncHttpHandler

logger = logging.getLogger(__name__)


class RegistrationLinkRepository:
    """
    BFF repository for registration links via db-service.
    """

    def __init__(self, http_client: AsyncHttpHandler):
        self.client = http_client
        self.base_url = settings.DB_SERVICE_URL
        self.endpoint = f"{self.base_url}api/v1/userprofile/registrationlinks"

    async def create(self, data: dict) -> dict:
        """Create a registration link."""
        return await self.client.async_post(self.endpoint, json_data=data)

    async def get(self, link_id: str) -> dict:
        """Get a registration link by ID."""
        return await self.client.async_get(f"{self.endpoint}/{link_id}")

    async def update(self, link_id: str, data: dict) -> dict:
        """Update a registration link."""
        return await self.client.async_patch(
            f"{self.endpoint}/{link_id}", json_data=data
        )

    async def delete(self, link_id: str) -> dict:
        """Soft-delete a registration link."""
        return await self.client.async_delete(f"{self.endpoint}/{link_id}")

    async def search(self, params: dict) -> dict:
        """Search registration links."""
        return await self.client.async_get(
            f"{self.endpoint}/search", params=params
        )

    async def get_by_token(self, token: str) -> dict | None:
        """Find a registration link by token."""
        result = await self.client.async_get(
            f"{self.endpoint}/search",
            params={"token": token, "is_active": True, "limit": 1},
        )
        items = result.get("items") or []
        return items[0] if items else None

    async def list_by_estate(
        self,
        estate_id: str,
        page: int = 1,
        limit: int = 20,
    ) -> dict:
        """List active registration links for an estate."""
        return await self.client.async_get(
            f"{self.endpoint}/search",
            params={
                "estate_id": estate_id,
                "is_active": True,
                "page": page,
                "limit": limit,
            },
        )
