"""Add medication schedule timezone support.

Revision ID: c0a31a9e4b72
Revises: b22d2cbbc99f
"""

from alembic import op
import sqlalchemy as sa


revision = "c0a31a9e4b72"
down_revision = "b22d2cbbc99f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "medication_schedules",
        sa.Column(
            "timezone_name",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'UTC'"),
        ),
    )

    op.create_check_constraint(
        op.f("ck_medication_schedules_timezone_name"),
        "medication_schedules",
        "timezone_name IN ('UTC', 'Asia/Karachi')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_medication_schedules_timezone_name"),
        "medication_schedules",
        type_="check",
    )

    op.drop_column(
        "medication_schedules",
        "timezone_name",
    )