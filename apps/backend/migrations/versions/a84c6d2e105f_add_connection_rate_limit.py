"""Enable persistent connection request rate limiting.

Revision ID: a84c6d2e105f
Revises: f73b5c9d104e
"""

from alembic import op
import sqlalchemy as sa


revision = "a84c6d2e105f"
down_revision = "f73b5c9d104e"
branch_labels = None
depends_on = None


OLD_OPERATIONS = (
    "operation IN ("
    "'login', "
    "'register', "
    "'refresh', "
    "'social_start', "
    "'social_callback', "
    "'social_exchange', "
    "'social_native', "
    "'providers'"
    ")"
)

NEW_OPERATIONS = (
    "operation IN ("
    "'login', "
    "'register', "
    "'refresh', "
    "'social_start', "
    "'social_callback', "
    "'social_exchange', "
    "'social_native', "
    "'providers', "
    "'connection_request'"
    ")"
)


def replace_constraint(condition: str) -> None:
    name = op.f(
        "ck_auth_rate_limit_buckets_operation"
    )

    op.drop_constraint(
        name,
        "auth_rate_limit_buckets",
        type_="check",
    )

    op.create_check_constraint(
        name,
        "auth_rate_limit_buckets",
        condition,
    )


def upgrade() -> None:
    replace_constraint(NEW_OPERATIONS)


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM auth_rate_limit_buckets "
            "WHERE operation = 'connection_request'"
        )
    )

    replace_constraint(OLD_OPERATIONS)