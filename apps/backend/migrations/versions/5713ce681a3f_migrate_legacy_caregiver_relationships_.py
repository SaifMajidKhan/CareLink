"""migrate legacy caregiver relationships to explicit consent

Revision ID: 5713ce681a3f
Revises: ace9ffdbdf37
Create Date: 2026-12-06 21:07:47.942045

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5713ce681a3f'
down_revision: Union[str, Sequence[str], None] = 'ace9ffdbdf37'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    """Migrate legacy relationships without granting consent."""

    # Previously active relationships require fresh consent.
    op.execute(
        sa.text("""
            UPDATE patient_caregivers
            SET
                status = 'pending',
                is_active = FALSE,
                responded_at = NULL
            WHERE status IS NULL
              AND is_active IS TRUE
        """)
    )

    # Previously inactive relationships remain inaccessible.
    op.execute(
        sa.text("""
            UPDATE patient_caregivers
            SET
                status = 'revoked',
                is_active = FALSE,
                responded_at = NULL
            WHERE status IS NULL
              AND is_active IS FALSE
        """)
    )


def downgrade() -> None:
    """Prevent unsafe reversal of consent migration."""

    raise RuntimeError(
        "This consent data migration cannot be safely reversed. "
        "Restore a verified pre-migration backup if necessary."
    )
