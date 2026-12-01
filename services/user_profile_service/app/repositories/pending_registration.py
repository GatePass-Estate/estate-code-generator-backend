import logging

from app.core.config import settings
from app.libs.http_handler import AsyncHttpHandler

logger = logging.getLogger(__name__)


class PendingRegistrationRepository:
    """
    BFF repository for pending registrations via db-service.
    """

    def __init__(self, http_client: AsyncHttpHandler):
        self.client = http_client
        self.base_url = settings.DB_SERVICE_URL
        self.endpoint = (
            f"{self.base_url}api/v1/userprofile/pendingregistrations"
        )

    async def create(self, data: dict) -> dict:
        """Create a pending registration."""
        return await self.client.async_post(self.endpoint, json_data=data)

    async def get(self, registration_id: str) -> dict:
        """Get a pending registration by ID."""
        return await self.client.async_get(
            f"{self.endpoint}/{registration_id}"
        )

    async def update(self, registration_id: str, data: dict) -> dict:
        """Update a pending registration."""
        return await self.client.async_patch(
            f"{self.endpoint}/{registration_id}", json_data=data
        )

    async def delete(self, registration_id: str) -> dict:
        """Soft-delete a pending registration."""
        return await self.client.async_delete(
            f"{self.endpoint}/{registration_id}"
        )

    async def search(self, params: dict) -> dict:
        """Search pending registrations."""
        return await self.client.async_get(
            f"{self.endpoint}/search", params=params
        )

    async def list_by_estate(
        self,
        estate_id: str,
        status: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> dict:
        """List pending registrations for an estate."""
        params = {
            "estate_id": estate_id,
            "page": page,
            "limit": limit,
        }
        if status:
            params["status_filter"] = status
        return await self.client.async_get(
            f"{self.endpoint}/search", params=params
        )

    async def check_duplicate_email(self, email: str, estate_id: str) -> bool:
        """Check if a pending registration with this email exists."""
        result = await self.client.async_get(
            f"{self.endpoint}/search",
            params={
                "email": email,
                "estate_id": estate_id,
                "status_filter": "pending",
                "limit": 1,
            },
        )
        items = result.get("items") or []
        return len(items) > 0
