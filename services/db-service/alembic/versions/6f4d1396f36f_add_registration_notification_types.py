"""add registration notification types

Revision ID: 6f4d1396f36f
Revises: 242d58059fe7
Create Date: 2026-12-02 08:59:31.736428

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "6f4d1396f36f"
down_revision: Union[str, None] = "242d58059fe7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE core.notificationtype"
        " ADD VALUE IF NOT EXISTS 'REGISTRATION_PENDING'"
    )
    op.execute(
        "ALTER TYPE core.notificationtype"
        " ADD VALUE IF NOT EXISTS 'GUEST_CODE_SENT'"
    )


def downgrade() -> None:
    # PostgreSQL does not support removing enum values.
    pass
