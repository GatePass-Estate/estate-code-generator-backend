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


class RegistrationLinkBase(BaseModel):
    """
    Base registration-link model.

    Attributes:
        estate_id (UUID): Estate this link belongs to.
        created_by (UUID): User who generated the link.
        token (str): Unique url-safe token.
        is_active (bool): Whether the link is active.
        expires_at (DateTime): Optional expiration.
    """

    estate_id: UUID4 = Field(..., description="Estate this link belongs to")
    created_by: UUID4 = Field(..., description="User who generated the link")
    token: str = Field(..., description="Unique url-safe token")
    is_active: bool = Field(
        default=True, description="Whether the link is active"
    )
    expires_at: Optional[datetime] = Field(
        default=None, description="Optional expiration timestamp"
    )

    @field_serializer("estate_id")
    def serialize_estate_id(self, value: UUID4) -> str:
        return str(value)

    @field_serializer("created_by")
    def serialize_created_by(self, value: UUID4) -> str:
        return str(value)

    model_config = model_config


class CreateRequest(RegistrationLinkBase):
    """
    Request model to CREATE a registration link.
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
    Request model to UPDATE a registration link.

    Attributes:
        is_active (bool): Toggle link active status.
        expires_at (DateTime): Update expiration.
    """

    is_active: Optional[bool] = Field(
        default=None, description="Whether the link is active"
    )
    expires_at: Optional[datetime] = Field(
        default=None, description="Expiration timestamp"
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


class GetResponse(SharedModel, RegistrationLinkBase):
    """
    Response model for GET by id.
    """


class SearchRequest(BaseSearchRequest):
    """
    Request model to search registration links.

    Attributes:
        estate_id (UUID): Filter by estate.
        created_by (UUID): Filter by creator.
        token (str): Filter by token.
        is_active (bool): Filter by active status.
    """

    estate_id: Optional[UUID4] = Field(
        default=None, description="Filter by estate"
    )
    created_by: Optional[UUID4] = Field(
        default=None, description="Filter by creator"
    )
    token: Optional[str] = Field(default=None, description="Filter by token")
    is_active: Optional[bool] = Field(
        default=None, description="Filter by active status"
    )


class ListResponse(BaseListResponse):
    """
    Response model for paginated registration-link lists.
    """

    items: List[GetResponse] = Field(
        ..., description="List of registration-link records"
    )
