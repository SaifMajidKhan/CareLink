"""Add grouped medication schedule metadata.

Revision ID: d42b83e6a109
Revises: c0a31a9e4b72
"""

from alembic import op
import sqlalchemy as sa


revision = "d42b83e6a109"
down_revision = "c0a31a9e4b72"
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.add_column(
        "medications",
        sa.Column(
            "is_grouped_schedule",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    op.add_column(
        "medications",
        sa.Column(
            "is_important",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    op.add_column(
        "medications",
        sa.Column(
            "group_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )

    op.alter_column(
        "medications",
        "dosage",
        existing_type=sa.String(length=100),
        type_=sa.String(length=300),
        existing_nullable=False,
    )


def downgrade() -> None:

    connection = op.get_bind()

    existing_group = connection.execute(
        sa.text(
            """
            SELECT 1
            FROM medications
            WHERE is_grouped_schedule = true
               OR length(dosage) > 100
            LIMIT 1
            """
        )
    ).scalar()

    if existing_group is not None:
        raise RuntimeError(
            "Cannot safely downgrade grouped medications"
        )

    op.alter_column(
        "medications",
        "dosage",
        existing_type=sa.String(length=300),
        type_=sa.String(length=100),
        existing_nullable=False,
    )

    op.drop_column("medications", "group_version")
    op.drop_column("medications", "is_important")
    op.drop_column("medications", "is_grouped_schedule")