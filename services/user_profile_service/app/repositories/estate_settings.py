import logging

from app.core.config import settings
from app.libs.http_handler import AsyncHttpHandler

logger = logging.getLogger(__name__)


class EstateSettingsRepository:
    """
    BFF repository for estate settings via db-service.
    """

    def __init__(self, http_client: AsyncHttpHandler):
        self.client = http_client
        self.base_url = settings.DB_SERVICE_URL
        self.endpoint = f"{self.base_url}api/v1/userprofile/estatesettings"

    async def get_by_estate_id(self, estate_id: str) -> dict | None:
        """Return the settings row for the given estate, or None."""
        result = await self.client.async_get(
            f"{self.endpoint}/search",
            params={"estate_id": estate_id, "limit": 1},
        )
        items = result.get("items") or []
        return items[0] if items else None

    async def create(self, estate_id: str, require_kyc: bool = True) -> dict:
        """Create a default settings row for the estate."""
        return await self.client.async_post(
            self.endpoint,
            json_data={"estate_id": estate_id, "require_kyc": require_kyc},
        )

    async def update(self, settings_id: str, data: dict) -> dict:
        """Update an existing settings row."""
        return await self.client.async_patch(
            f"{self.endpoint}/{settings_id}",
            json_data=data,
        )
