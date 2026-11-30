import logging

from sqlalchemy import Boolean, Column, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import BaseModelDB

logger = logging.getLogger(__name__)


class EstateSettings(BaseModelDB):
    """
    Configurable feature flags per estate.

    Attributes:
        id (UUID): Unique identifier.
        created_at (DateTime): Created timestamp.
        updated_at (DateTime): Updated timestamp.
        deleted_at (Optional[DateTime]): UTC Time when the item was deleted.
        is_deleted (Optional[Boolean]): Flag to indicate if the item is (soft)
            deleted.
        estate_id (UUID): Estate this settings row belongs to (unique).
        require_kyc (bool): Whether KYC / ID verification is required for
            estate members.  Defaults to True.
    """

    __tablename__ = "estate_settings"
    __table_args__ = (
        UniqueConstraint(
            "estate_id",
            name="uq_estate_settings_estate_id",
        ),
        {"schema": "core"},
    )

    estate_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.estates.id", ondelete="CASCADE"),
        nullable=False,
    )
    require_kyc = Column(
        Boolean,
        nullable=False,
        server_default="true",
        doc="When false, users without approved ID can use the app",
    )
