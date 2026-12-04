import logging

from sqlalchemy import Column, DateTime, Enum, String, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import BaseModelDB
from app.schemas.user_profile.pending_registrations import (
    Gender,
    PendingRegistrationRole,
    RegistrationStatus,
)

logger = logging.getLogger(__name__)


class PendingRegistrations(BaseModelDB):
    """
    SQLAlchemy model for pending_registrations table.

    Attributes:
        id (UUID): Unique identifier.
        created_at (DateTime): Created timestamp.
        updated_at (DateTime): Updated timestamp.
        deleted_at (Optional[DateTime]): UTC Time when the item was deleted.
        is_deleted (Optional[Boolean]): Flag for soft delete.
        estate_id (UUID): Estate this registration is for.
        registration_link_id (UUID): Link used to register.
        first_name (str): Applicant's first name.
        last_name (str): Applicant's last name.
        email (str): Applicant's email.
        phone_number (str): Optional phone number.
        home_address (str): Applicant's home address.
        gender (Gender): Applicant's gender.
        role (PendingRegistrationRole): Requested role (resident/security).
        status (RegistrationStatus): Review status.
        reviewed_by (UUID): Admin who reviewed.
        reviewed_at (DateTime): When reviewed.
    """

    __tablename__ = "pending_registrations"
    __table_args__ = {"schema": "core"}

    estate_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.estates.id", ondelete="CASCADE"),
        nullable=False,
    )
    registration_link_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.registration_links.id", ondelete="CASCADE"),
        nullable=False,
    )
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    phone_number = Column(String, nullable=True)
    home_address = Column(String, nullable=False)
    gender = Column(
        Enum(
            Gender,
            name="gender",
            schema="core",
            create_type=False,
        ),
        nullable=False,
    )
    role = Column(
        Enum(
            PendingRegistrationRole,
            name="pending_registration_role",
            schema="core",
            create_type=False,
            values_callable=lambda e: [i.value for i in e],
        ),
        nullable=False,
    )
    status = Column(
        Enum(
            RegistrationStatus,
            name="registration_status",
            schema="core",
            create_type=False,
            values_callable=lambda e: [i.value for i in e],
        ),
        nullable=False,
        server_default="pending",
    )
    reviewed_by = Column(
        UUID(as_uuid=True),
        ForeignKey("core.users.id"),
        nullable=True,
    )
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
