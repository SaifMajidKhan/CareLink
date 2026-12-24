"""Track caregiver connection invitation direction.

Revision ID: f73b5c9d104e
Revises: e61a4b8c203d
"""

from alembic import op
import sqlalchemy as sa


revision = "f73b5c9d104e"
down_revision = "e61a4b8c203d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "patient_caregivers",
        sa.Column(
            "initiated_by",
            sa.String(length=20),
            nullable=False,
            server_default="patient",
        ),
    )

    op.create_check_constraint(
        op.f("ck_patient_caregivers_initiated_by"),
        "patient_caregivers",
        "initiated_by IN ('patient', 'caregiver')",
    )


def downgrade() -> None:
    existing = op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM patient_caregivers "
            "WHERE initiated_by = 'caregiver' "
            "LIMIT 1"
        )
    ).scalar()

    if existing is not None:
        raise RuntimeError(
            "Cannot safely discard caregiver-initiated consent"
        )

    op.drop_constraint(
        op.f("ck_patient_caregivers_initiated_by"),
        "patient_caregivers",
        type_="check",
    )

    op.drop_column(
        "patient_caregivers",
        "initiated_by",
    )