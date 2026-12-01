from typing import List, Optional

from pydantic import UUID4, BaseModel, ConfigDict, Field, field_serializer

__all__ = [
    "AdminViewResponse",
    "ListAdminViewResponse",
]

model_config = ConfigDict(
    from_attributes=True,
    extra="ignore",
)


class AdminViewResponse(BaseModel):
    """Public-facing admin profile (no ID documents)."""

    id: UUID4 = Field(..., description="Admin user ID")
    first_name: str = Field(..., description="First name")
    last_name: str = Field(..., description="Last name")
    email: str = Field(..., description="Email address")
    phone_number: Optional[str] = Field(None, description="Phone number")
    home_address: Optional[str] = Field(None, description="Home address")
    role: str = Field(..., description="Role: admin or primary_admin")

    @field_serializer("id")
    def serialize_id(self, value: UUID4) -> str:
        return str(value)

    model_config = model_config


class ListAdminViewResponse(BaseModel):
    """Paginated list of estate admins."""

    total: int = Field(..., description="Total number of admins")
    page: int = Field(..., description="Current page number")
    limit: int = Field(..., description="Number of items per page")
    items: List[AdminViewResponse] = Field(
        ..., description="List of admin profiles"
    )

    model_config = model_config
