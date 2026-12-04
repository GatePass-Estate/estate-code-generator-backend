from typing import Optional

from pydantic import BaseModel, Field


class GetEstateSettingsResponse(BaseModel):
    """Response when fetching estate settings."""

    id: str = Field(..., description="Settings record ID")
    estate_id: str = Field(..., description="Estate ID")
    require_kyc: bool = Field(
        ..., description="Whether KYC / ID verification is required"
    )


class UpdateEstateSettingsRequest(BaseModel):
    """Request to toggle estate feature flags."""

    require_kyc: Optional[bool] = Field(
        default=None,
        description="Toggle KYC / ID verification requirement",
    )
