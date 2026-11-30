"""add guest email and visitor note

Revision ID: 3baa4805381f
Revises: e75928bd9609
Create Date: 2026-11-30 15:41:42.022581

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3baa4805381f"
down_revision: Union[str, None] = "e75928bd9609"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "guests",
        sa.Column("email", sa.String(), nullable=True),
        schema="core",
    )
    op.add_column(
        "visitorlog",
        sa.Column("additional_note", sa.Text(), nullable=True),
        schema="core",
    )


def downgrade() -> None:
    op.drop_column("visitorlog", "additional_note", schema="core")
    op.drop_column("guests", "email", schema="core")
