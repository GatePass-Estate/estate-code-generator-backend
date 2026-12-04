"""add subordinates

Revision ID: 1c183f354522
Revises: 3baa4805381f
Create Date: 2026-11-30 20:28:07.936012

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "1c183f354522"
down_revision: Union[str, None] = "3baa4805381f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "guests",
        sa.Column(
            "is_subordinate",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema="core",
    )
    op.add_column(
        "visitorlog",
        sa.Column(
            "is_subordinate",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema="core",
    )


def downgrade() -> None:
    op.drop_column("visitorlog", "is_subordinate", schema="core")
    op.drop_column("guests", "is_subordinate", schema="core")
