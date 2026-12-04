from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class PendingRegistrationRole(str, Enum):
    RESIDENT = "resident"
    SECURITY = "security"


class RegistrationStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DENIED = "denied"


# --- Registration Link schemas ---


class GenerateLinkRequest(BaseModel):
    """Request to generate a registration link."""

    expires_at: Optional[datetime] = Field(
        default=None,
        description="Optional expiration for the link",
    )


class GenerateLinkResponse(BaseModel):
    """Response after generating a registration link."""

    id: str = Field(..., description="Registration link ID")
    token: str = Field(..., description="URL-safe token")
    registration_url: str = Field(
        ..., description="Full registration URL for sharing"
    )
    is_active: bool = Field(..., description="Whether link is active")
    expires_at: Optional[datetime] = Field(
        default=None, description="Expiration timestamp"
    )
    created_at: datetime = Field(..., description="Creation timestamp")


class RegistrationLinkResponse(BaseModel):
    """Response for a single registration link."""

    id: str = Field(..., description="Registration link ID")
    estate_id: str = Field(..., description="Estate ID")
    created_by: str = Field(..., description="Creator user ID")
    token: str = Field(..., description="URL-safe token")
    is_active: bool = Field(..., description="Whether link is active")
    expires_at: Optional[datetime] = Field(
        default=None, description="Expiration timestamp"
    )
    created_at: datetime = Field(..., description="Creation timestamp")


class RegistrationLinkListResponse(BaseModel):
    """Paginated list of registration links."""

    items: List[RegistrationLinkResponse] = Field(
        ..., description="List of registration links"
    )
    total: int = Field(..., description="Total count")
    page: int = Field(..., description="Current page")
    limit: int = Field(..., description="Items per page")


# --- Apply (public) schemas ---


class ValidateLinkResponse(BaseModel):
    """Response when validating a registration link token."""

    valid: bool = Field(..., description="Whether the token is valid")
    estate_name: str = Field(..., description="Name of the estate")
    estate_city: str | None = Field(None, description="City of the estate")
    estate_postal_code: str | None = Field(
        None, description="Postal code of the estate"
    )
    estate_state: str | None = Field(None, description="State of the estate")


class ApplyRegistrationRequest(BaseModel):
    """Public request to self-register via a token."""

    token: str = Field(..., description="Registration link token")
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


class ApplyRegistrationResponse(BaseModel):
    """Response after submitting a registration application."""

    id: str = Field(..., description="Pending registration ID")
    message: str = Field(
        default="Registration submitted successfully. "
        "An admin will review your application.",
        description="Confirmation message",
    )


# --- Pending registration schemas ---


class PendingRegistrationResponse(BaseModel):
    """Response for a single pending registration."""

    id: str = Field(..., description="Pending registration ID")
    estate_id: str = Field(..., description="Estate ID")
    registration_link_id: str = Field(..., description="Registration link ID")
    first_name: str = Field(..., description="Applicant's first name")
    last_name: str = Field(..., description="Applicant's last name")
    email: str = Field(..., description="Applicant's email")
    phone_number: Optional[str] = Field(
        default=None, description="Phone number"
    )
    home_address: str = Field(..., description="Applicant's home address")
    gender: Gender = Field(..., description="Applicant's gender")
    role: PendingRegistrationRole = Field(..., description="Requested role")
    status: RegistrationStatus = Field(..., description="Review status")
    reviewed_by: Optional[str] = Field(
        default=None, description="Reviewer user ID"
    )
    reviewed_at: Optional[datetime] = Field(
        default=None, description="When reviewed"
    )
    created_at: datetime = Field(..., description="When applied")


class PendingRegistrationListResponse(BaseModel):
    """Paginated list of pending registrations."""

    items: List[PendingRegistrationResponse] = Field(
        ..., description="List of pending registrations"
    )
    total: int = Field(..., description="Total count")
    page: int = Field(..., description="Current page")
    limit: int = Field(..., description="Items per page")
