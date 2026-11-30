"""add caregiver relationship consent fields

Revision ID: ace9ffdbdf37
Revises: 7e4cc329d468
Create Date: 2026-11-30 19:09:15.608269

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ace9ffdbdf37'
down_revision: Union[str, Sequence[str], None] = '7e4cc329d468'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.add_column(
        "patient_caregivers",
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=True,
        ),
    )

    op.add_column(
        "patient_caregivers",
        sa.Column(
            "responded_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_check_constraint(
        "ck_caregiver_relationship_status",
        "patient_caregivers",
        "status IN ('pending', 'accepted', 'declined', 'revoked')",
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        op.f(
            "ck_patient_caregivers_ck_caregiver_relationship_status"
        ),
        "patient_caregivers",
        type_="check",
    )

    op.drop_column(
        "patient_caregivers",
        "responded_at",
    )

    op.drop_column(
        "patient_caregivers",
        "status",
    )