"""notifications: transaction_id must not be null

Revision ID: 3e8f2a6b91d4
Revises: 9d0c87e08e2b
Create Date: 2026-12-27 10:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3e8f2a6b91d4'
down_revision: Union[str, Sequence[str], None] = '9d0c87e08e2b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Old rows from before the column existed may have NULL. They cannot be filled in
    # automatically, so stop with a clear message instead of deleting anything.
    null_rows = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM notifications WHERE transaction_id IS NULL"
    )).scalar()
    if null_rows:
        raise RuntimeError(
            f"{null_rows} notification row(s) have transaction_id NULL. "
            "Look at them, delete or fix them, then run the migration again."
        )
    op.alter_column("notifications", "transaction_id", existing_type=sa.String(50), nullable=False)


def downgrade() -> None:
    op.alter_column("notifications", "transaction_id", existing_type=sa.String(50), nullable=True)