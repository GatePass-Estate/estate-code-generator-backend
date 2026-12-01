"""add self registration tables

Revision ID: 242d58059fe7
Revises: 5530d12dfa02
Create Date: 2026-12-01 13:08:12.024121

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "242d58059fe7"
down_revision: Union[str, None] = "5530d12dfa02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create new enums
    pending_registration_role = postgresql.ENUM(
        "resident",
        "security",
        name="pending_registration_role",
        schema="core",
        create_type=False,
    )
    pending_registration_role.create(op.get_bind(), checkfirst=True)

    registration_status = postgresql.ENUM(
        "pending",
        "accepted",
        "denied",
        name="registration_status",
        schema="core",
        create_type=False,
    )
    registration_status.create(op.get_bind(), checkfirst=True)

    # registration_links table
    op.create_table(
        "registration_links",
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
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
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
        sa.UniqueConstraint("token", name="uq_registration_links_token"),
        schema="core",
    )

    # pending_registrations table
    op.create_table(
        "pending_registrations",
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
            "registration_link_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.registration_links.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("first_name", sa.String(), nullable=False),
        sa.Column("last_name", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("phone_number", sa.String(), nullable=True),
        sa.Column("home_address", sa.String(), nullable=False),
        sa.Column(
            "gender",
            postgresql.ENUM(name="gender", schema="core", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "role",
            postgresql.ENUM(
                name="pending_registration_role",
                schema="core",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                name="registration_status",
                schema="core",
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=True,
        ),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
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
        schema="core",
    )


def downgrade() -> None:
    op.drop_table("pending_registrations", schema="core")
    op.drop_table("registration_links", schema="core")
    op.execute("DROP TYPE IF EXISTS core.registration_status")
    op.execute("DROP TYPE IF EXISTS core.pending_registration_role")
