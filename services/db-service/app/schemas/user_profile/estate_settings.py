from datetime import datetime
from typing import List, Optional

from pydantic import UUID4, BaseModel, Field, field_serializer

from app.schemas.base import (
    BaseListResponse,
    BaseSearchRequest,
    SharedModel,
    model_config,
)

__all__ = [
    "CreateRequest",
    "CreateResponse",
    "UpdateRequest",
    "UpdateResponse",
    "DeleteResponse",
    "GetResponse",
    "SearchRequest",
    "ListResponse",
]


class EstateSettingsBase(BaseModel):
    """
    Base estate-settings model containing common fields.

    Attributes:
        estate_id (UUID): Estate this settings row belongs to.
        require_kyc (bool): Whether KYC / ID verification is required.
    """

    estate_id: UUID4 = Field(
        ..., description="Estate this settings row belongs to"
    )

    @field_serializer("estate_id")
    def serialize_estate_id(self, value: UUID4) -> str:
        return str(value)

    require_kyc: bool = Field(
        default=True,
        description="Whether KYC / ID verification is required",
    )

    model_config = model_config


class CreateRequest(EstateSettingsBase):
    """
    Request model to CREATE an estate-settings record.
    """


class CreateResponse(BaseModel):
    """
    Response model after CREATE.

    Attributes:
        id (UUID): Unique identifier for the created record.
        created_at (DateTime): Creation timestamp.
    """

    id: UUID4 = Field(
        ..., description="Unique identifier for the created record"
    )

    @field_serializer("id")
    def serialize_id(self, value: UUID4) -> str:
        return str(value)

    created_at: datetime = Field(..., description="Creation timestamp")
    model_config = model_config


class UpdateRequest(BaseModel):
    """
    Request model to UPDATE estate settings.  All fields are optional;
    only supplied fields are updated.

    Attributes:
        require_kyc (bool): Toggle KYC requirement.
    """

    require_kyc: Optional[bool] = Field(
        default=None,
        description="Whether KYC / ID verification is required",
    )

    model_config = model_config


class UpdateResponse(CreateResponse):
    """
    Response model after UPDATE.

    Attributes:
        id (UUID): Unique identifier.
        created_at (DateTime): Creation timestamp.
        updated_at (DateTime): Last update timestamp.
    """

    updated_at: datetime = Field(..., description="Last updated timestamp")


class DeleteResponse(BaseModel):
    """
    Response model after DELETE (soft delete).

    Attributes:
        is_deleted: Whether the record was deleted.
        deleted_at: UTC timestamp of deletion.
    """

    is_deleted: bool = Field(
        default=True, description="Flag indicating soft delete"
    )
    deleted_at: datetime = Field(..., description="UTC timestamp of deletion")
    model_config = model_config


class GetResponse(SharedModel, EstateSettingsBase):
    """
    Response model for GET by id.
    """


class SearchRequest(BaseSearchRequest):
    """
    Request model to search estate settings with optional filters.

    Attributes:
        estate_id (UUID): Filter by estate.
        require_kyc (bool): Filter by KYC flag.
    """

    estate_id: Optional[UUID4] = Field(
        default=None, description="Filter by estate"
    )
    require_kyc: Optional[bool] = Field(
        default=None, description="Filter by KYC requirement"
    )


class ListResponse(BaseListResponse):
    """
    Response model for paginated estate-settings lists.
    """

    items: List[GetResponse] = Field(
        ..., description="List of estate-settings records"
    )
