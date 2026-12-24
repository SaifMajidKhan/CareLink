"""Enable safe account deletion.

Revision ID: c06e8f4a317b
Revises: b95d7e3f206a
"""

from alembic import op
import sqlalchemy as sa


revision = "c06e8f4a317b"
down_revision = "b95d7e3f206a"
branch_labels = None
depends_on = None


FK_NAME = "fk_adherence_events_recorded_by_user_id_users"


def upgrade() -> None:
    op.drop_constraint(
        FK_NAME,
        "adherence_events",
        type_="foreignkey",
    )

    op.alter_column(
        "adherence_events",
        "recorded_by_user_id",
        existing_type=sa.Uuid(),
        nullable=True,
    )

    op.create_foreign_key(
        FK_NAME,
        "adherence_events",
        "users",
        ["recorded_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    connection = op.get_bind()

    anonymous_events = connection.scalar(
        sa.text(
            """
            SELECT COUNT(*)
            FROM adherence_events
            WHERE recorded_by_user_id IS NULL
            """
        )
    )

    if anonymous_events:
        raise RuntimeError(
            "Cannot restore mandatory recorder attribution "
            "while anonymous adherence records exist"
        )

    op.drop_constraint(
        FK_NAME,
        "adherence_events",
        type_="foreignkey",
    )

    op.alter_column(
        "adherence_events",
        "recorded_by_user_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    op.create_foreign_key(
        FK_NAME,
        "adherence_events",
        "users",
        ["recorded_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )