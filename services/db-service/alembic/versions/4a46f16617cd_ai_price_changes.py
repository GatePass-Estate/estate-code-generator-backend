"""ai price changes

Revision ID: 4a46f16617cd
Revises: 6f4d1396f36f
Create Date: 2026-12-04 12:03:16.170080

Update tier-2 AI feature prices from 6500 to 4000 NGN for
access_anomaly_detection_tier_2 and incident_report_summary_tier_2.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4a46f16617cd"
down_revision: Union[str, None] = "6f4d1396f36f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FEATURE_KEYS = [
    "access_anomaly_detection_tier_2",
    "incident_report_summary_tier_2",
]
_NEW_PRICE = 400_000  # ₦4,000 in kobo
_OLD_PRICE = 650_000  # ₦6,500 in kobo


def upgrade() -> None:
    """Lower tier-2 AI prices from 6500 to 4000 NGN."""
    op.get_bind().execute(
        sa.text(
            "UPDATE core.feature_unit_price"
            " SET feature_unit_price = :new_price"
            " WHERE ai_feature_id IN ("
            "   SELECT id FROM core.ai_feature"
            "   WHERE feature_key = ANY(:keys)"
            " )"
        ),
        {"new_price": _NEW_PRICE, "keys": _FEATURE_KEYS},
    )


def downgrade() -> None:
    """Revert tier-2 AI prices back to 6500 NGN."""
    op.get_bind().execute(
        sa.text(
            "UPDATE core.feature_unit_price"
            " SET feature_unit_price = :old_price"
            " WHERE ai_feature_id IN ("
            "   SELECT id FROM core.ai_feature"
            "   WHERE feature_key = ANY(:keys)"
            " )"
        ),
        {"old_price": _OLD_PRICE, "keys": _FEATURE_KEYS},
    )
