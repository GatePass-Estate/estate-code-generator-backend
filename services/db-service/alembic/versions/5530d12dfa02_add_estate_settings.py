"""add estate settings

Revision ID: 5530d12dfa02
Revises: 1c183f354522
Create Date: 2026-11-30 22:34:31.862608

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "5530d12dfa02"
down_revision: Union[str, None] = "1c183f354522"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "estate_settings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "estate_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.estates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "require_kyc",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "deleted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("estate_id", name="uq_estate_settings_estate_id"),
        schema="core",
    )


def downgrade() -> None:
    op.drop_table("estate_settings", schema="core")
