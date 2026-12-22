"""Create persistent dose report revisions.

Revision ID: e61a4b8c203d
Revises: d42b83e6a109
"""

from alembic import op
import sqlalchemy as sa


revision = "e61a4b8c203d"
down_revision = "d42b83e6a109"
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "dose_report_revisions",

        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "patient_id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "event_id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "request_id",
            sa.String(length=80),
            nullable=True,
        ),

        sa.Column(
            "request_digest",
            sa.String(length=64),
            nullable=True,
        ),

        sa.Column(
            "response",
            sa.JSON(),
            nullable=False,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint(
            "id",
            name=op.f(
                "pk_dose_report_revisions"
            ),
        ),

        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["users.id"],
            ondelete="CASCADE",
            name=op.f(
                "fk_dose_report_revisions_patient_id_users"
            ),
        ),

        sa.ForeignKeyConstraint(
            ["event_id"],
            ["adherence_events.id"],
            ondelete="CASCADE",
            name=op.f(
                "fk_dose_report_revisions_event_id_adherence_events"
            ),
        ),

        sa.UniqueConstraint(
            "patient_id",
            "request_id",
            name="uq_dose_report_patient_request",
        ),

        sa.UniqueConstraint(
            "event_id",
            "version",
            name="uq_dose_report_event_version",
        ),

        sa.CheckConstraint(
            "version >= 1",
            name=op.f(
                "ck_dose_report_revisions_version_positive"
            ),
        ),

        sa.CheckConstraint(
            """
            (request_id IS NULL AND request_digest IS NULL)
            OR
            (
                request_id IS NOT NULL
                AND request_digest IS NOT NULL
                AND length(request_digest) = 64
            )
            """,
            name=op.f(
                "ck_dose_report_revisions_request_metadata"
            ),
        ),
    )


def downgrade() -> None:

    existing = op.get_bind().execute(
        sa.text(
            "SELECT 1 "
            "FROM dose_report_revisions "
            "LIMIT 1"
        )
    ).scalar()

    if existing is not None:
        raise RuntimeError(
            "Cannot safely downgrade stored report history"
        )

    op.drop_table(
        "dose_report_revisions"
    )