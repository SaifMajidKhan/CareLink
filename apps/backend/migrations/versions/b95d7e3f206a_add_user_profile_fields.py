"""Add unified user profile fields.

Revision ID: b95d7e3f206a
Revises: a84c6d2e105f
"""

from alembic import op
import sqlalchemy as sa


revision = "b95d7e3f206a"
down_revision = "a84c6d2e105f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "condition",
            sa.String(length=20),
            server_default="",
            nullable=False,
        ),
    )

    op.add_column(
        "users",
        sa.Column(
            "clinic_name",
            sa.String(length=120),
            server_default="",
            nullable=False,
        ),
    )

    op.create_check_constraint(
        op.f("ck_users_profile_condition"),
        "users",
        "condition IN ('', 'hypertension', 'diabetes', 'both')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_users_profile_condition"),
        "users",
        type_="check",
    )

    op.drop_column("users", "clinic_name")
    op.drop_column("users", "condition")