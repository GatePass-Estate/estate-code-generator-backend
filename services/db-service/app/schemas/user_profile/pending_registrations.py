from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import (
    UUID4,
    BaseModel,
    EmailStr,
    Field,
    field_serializer,
    field_validator,
)

from app.schemas.base import (
    BaseListResponse,
    BaseSearchRequest,
    SharedModel,
    model_config,
)

__all__ = [
    "Gender",
    "PendingRegistrationRole",
    "RegistrationStatus",
    "CreateRequest",
    "CreateResponse",
    "UpdateRequest",
    "UpdateResponse",
    "DeleteResponse",
    "GetResponse",
    "SearchRequest",
    "ListResponse",
]


class Gender(str, Enum):
    """
    Enumeration of supported gender options.
    """

    MALE = "male"
    FEMALE = "female"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class PendingRegistrationRole(str, Enum):
    """
    Allowed roles for self-registration.
    """

    RESIDENT = "resident"
    SECURITY = "security"


class RegistrationStatus(str, Enum):
    """
    Status of a pending registration.
    """

    PENDING = "pending"
    ACCEPTED = "accepted"
    DENIED = "denied"


class PendingRegistrationBase(BaseModel):
    """
    Base pending-registration model.

    Attributes:
        estate_id (UUID): Estate this registration is for.
        registration_link_id (UUID): Link used to register.
        first_name (str): Applicant's first name.
        last_name (str): Applicant's last name.
        email (EmailStr): Applicant's email.
        phone_number (str): Optional phone number.
        home_address (str): Applicant's home address.
        gender (Gender): Applicant's gender.
        role (PendingRegistrationRole): Requested role.
        status (RegistrationStatus): Review status.
        reviewed_by (UUID): Admin who reviewed.
        reviewed_at (DateTime): When reviewed.
    """

    estate_id: UUID4 = Field(
        ..., description="Estate this registration is for"
    )
    registration_link_id: UUID4 = Field(
        ..., description="Registration link used"
    )
    first_name: str = Field(
        ..., min_length=1, description="Applicant's first name"
    )
    last_name: str = Field(
        ..., min_length=1, description="Applicant's last name"
    )
    email: EmailStr = Field(..., description="Applicant's email")
    phone_number: Optional[str] = Field(
        default=None, description="Applicant's phone number"
    )
    home_address: str = Field(
        ..., min_length=1, description="Applicant's home address"
    )
    gender: Gender = Field(..., description="Applicant's gender")
    role: PendingRegistrationRole = Field(
        ..., description="Requested role (resident or security)"
    )
    status: RegistrationStatus = Field(
        default=RegistrationStatus.PENDING,
        description="Review status",
    )
    reviewed_by: Optional[UUID4] = Field(
        default=None, description="Admin who reviewed"
    )
    reviewed_at: Optional[datetime] = Field(
        default=None, description="When reviewed"
    )

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def _capitalize_name(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip().capitalize()
        return v

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_serializer("estate_id")
    def serialize_estate_id(self, value: UUID4) -> str:
        return str(value)

    @field_serializer("registration_link_id")
    def serialize_registration_link_id(self, value: UUID4) -> str:
        return str(value)

    @field_serializer("reviewed_by")
    def serialize_reviewed_by(self, value: UUID4) -> str:
        return str(value) if value else None

    model_config = model_config


class CreateRequest(PendingRegistrationBase):
    """
    Request model to CREATE a pending registration.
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
    Request model to UPDATE a pending registration.

    Attributes:
        status (RegistrationStatus): Update review status.
        reviewed_by (UUID): Admin who reviewed.
        reviewed_at (DateTime): When reviewed.
    """

    status: Optional[RegistrationStatus] = Field(
        default=None, description="Review status"
    )
    reviewed_by: Optional[UUID4] = Field(
        default=None, description="Admin who reviewed"
    )
    reviewed_at: Optional[datetime] = Field(
        default=None, description="When reviewed"
    )

    @field_serializer("reviewed_by")
    def serialize_reviewed_by(self, value: UUID4) -> str:
        return str(value) if value else None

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


class GetResponse(SharedModel, PendingRegistrationBase):
    """
    Response model for GET by id.
    """


class SearchRequest(BaseSearchRequest):
    """
    Request model to search pending registrations.

    Attributes:
        estate_id (UUID): Filter by estate.
        registration_link_id (UUID): Filter by link.
        email (EmailStr): Filter by email.
        role (PendingRegistrationRole): Filter by role.
        status (RegistrationStatus): Filter by status.
        reviewed_by (UUID): Filter by reviewer.
    """

    estate_id: Optional[UUID4] = Field(
        default=None, description="Filter by estate"
    )
    registration_link_id: Optional[UUID4] = Field(
        default=None, description="Filter by registration link"
    )
    email: Optional[EmailStr] = Field(
        default=None, description="Filter by email"
    )
    role: Optional[PendingRegistrationRole] = Field(
        default=None, description="Filter by role"
    )
    status: Optional[RegistrationStatus] = Field(
        default=None, description="Filter by status"
    )
    reviewed_by: Optional[UUID4] = Field(
        default=None, description="Filter by reviewer"
    )


class ListResponse(BaseListResponse):
    """
    Response model for paginated pending-registration lists.
    """

    items: List[GetResponse] = Field(
        ..., description="List of pending-registration records"
    )
