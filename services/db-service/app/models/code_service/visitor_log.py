import logging

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import BaseModelDB
from app.schemas.code_service.visitor_log import Gender, Relation

logger = logging.getLogger(__name__)


class VisitorLog(BaseModelDB):
    """
    SQLAlchemy model for workflow steps table in the database.

    Attributes:
        id (UUID): Unique identifier for visitor log entry.
        created_at (DateTime): Time when the model was created.
        updated_at (DateTime): Time when the model was last updated.
        deleted_at (Optional[DateTime]): UTC Time when the item was deleted.
        is_deleted (Optional[Boolean]): Flag to indicate if the item is (soft)
            deleted.
        user_id (UUID): Reference to the visited resident.
        estate_id (UUID): Reference to the estate.
        resident_fullname (str): Full name of the visited resident.
        visitor_fullname (str): Full name of the visitor.
        relationship_with_resident (Relationship): Relation: family, partner,
            friend, delivery, taxi, technician
        gender (Gender): Gender: male, female, prefer_not_to_say
        hashed_code (str): Visitor's generated access code.
        security_id (UUID): Security personnel who validated the visit
        visit_time (DateTime): Timestamp of visitor validation
    """

    __tablename__ = "visitorlog"
    __table_args__ = {"schema": "core"}

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.users.id"),
        nullable=False,
    )
    estate_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.estates.id"),
        nullable=False,
    )
    resident_fullname = Column(
        type_=String,
        nullable=False,
    )
    visitor_fullname = Column(
        type_=String,
        nullable=False,
    )
    relationship_with_resident = Column(
        type_=Enum(
            Relation,
            name="relation",
            schema="core",
            create_type=False,
        ),
        nullable=False,
        doc="Category of the step",
    )
    gender = Column(
        type_=Enum(
            Gender,
            name="gender",
            schema="core",
            create_type=False,
        ),
        nullable=False,
        doc="Gender of the visitor",
    )
    hashed_code = Column(
        type_=String,
        nullable=False,
    )
    security_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.users.id"),
        nullable=False,
    )
    visit_time = Column(
        type_=DateTime(timezone=True),
        nullable=False,
        server_default=func.timezone("UTC", func.now()),
        doc="UTC Timestamp of visit validation",
    )
    additional_note = Column(
        type_=Text,
        nullable=True,
        doc="Optional note from the resident about this visit",
    )
    is_subordinate = Column(
        Boolean,
        nullable=False,
        server_default="false",
        doc="Whether this visit was by a subordinate (internal guest)",
    )
