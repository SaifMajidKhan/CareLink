"""enforce caregiver consent integrity constraints

Revision ID: 5d7bfbe468d1
Revises: 5713ce681a3f
Create Date: 2026-12-06 21:25:04.358105

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5d7bfbe468d1'
down_revision: Union[str, Sequence[str], None] = '5713ce681a3f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    """Enforce caregiver consent integrity."""

    op.alter_column(
        "patient_caregivers",
        "status",
        existing_type=sa.String(length=20),
        nullable=False,
    )

    op.create_check_constraint(
        "ck_caregiver_consent_active",
        "patient_caregivers",
        """
        (
            status = 'accepted'
            AND is_active IS TRUE
        )
        OR
        (
            status IN (
                'pending',
                'declined',
                'revoked'
            )
            AND is_active IS FALSE
        )
        """,
    )

    op.create_check_constraint(
        "ck_caregiver_consent_response",
        "patient_caregivers",
        """
        (
            status = 'pending'
            AND responded_at IS NULL
        )
        OR
        (
            status IN ('accepted', 'declined')
            AND responded_at IS NOT NULL
        )
        OR
        (
            status = 'revoked'
        )
        """,
    )


def downgrade() -> None:
    """Remove caregiver consent integrity constraints."""

    op.drop_constraint(
        op.f(
            "ck_patient_caregivers_ck_caregiver_consent_response"
        ),
        "patient_caregivers",
        type_="check",
    )

    op.drop_constraint(
        op.f(
            "ck_patient_caregivers_ck_caregiver_consent_active"
        ),
        "patient_caregivers",
        type_="check",
    )

    op.alter_column(
        "patient_caregivers",
        "status",
        existing_type=sa.String(length=20),
        nullable=True,
    )
