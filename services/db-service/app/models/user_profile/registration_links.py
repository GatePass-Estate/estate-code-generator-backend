import logging

from sqlalchemy import Boolean, Column, DateTime, String, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import BaseModelDB

logger = logging.getLogger(__name__)


class RegistrationLinks(BaseModelDB):
    """
    SQLAlchemy model for registration_links table.

    Attributes:
        id (UUID): Unique identifier for each registration link.
        created_at (DateTime): Created timestamp.
        updated_at (DateTime): Updated timestamp.
        deleted_at (Optional[DateTime]): UTC Time when the item was deleted.
        is_deleted (Optional[Boolean]): Flag to indicate if the item is
            (soft) deleted.
        estate_id (UUID): Estate this link is for.
        created_by (UUID): User who created the link.
        token (str): Unique url-safe token.
        is_active (bool): Whether the link is still active.
        expires_at (DateTime): Optional expiration timestamp.
    """

    __tablename__ = "registration_links"
    __table_args__ = {"schema": "core"}

    estate_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core.estates.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by = Column(
        UUID(as_uuid=True),
        ForeignKey("core.users.id"),
        nullable=False,
    )
    token = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, nullable=False, server_default="true")
    expires_at = Column(DateTime(timezone=True), nullable=True)
