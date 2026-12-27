"""txn: unique + not null idempotency_key; composite history indexes replace single-column ones

Revision ID: 7c1d9e4a52b8
Revises: 4b73a6bf9cf1
Create Date: 2026-12-27 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7c1d9e4a52b8'
down_revision: Union[str, Sequence[str], None] = '4b73a6bf9cf1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) Stop early, with a clear message, if existing data would break the new rule.
    duplicates = op.get_bind().execute(sa.text(
        "SELECT idempotency_key, count(*) AS n FROM transaction "
        "GROUP BY idempotency_key HAVING count(*) > 1 LIMIT 5"
    )).fetchall()
    if duplicates:
        raise RuntimeError(
            "Cannot add the unique index: these idempotency_key values appear more than once: "
            f"{[tuple(row) for row in duplicates]}. Fix or remove the duplicates, then run the migration again."
        )

    # 2) NOT NULL (already true for databases made by create_all; this makes sure of it)
    op.alter_column("transaction", "idempotency_key", existing_type=sa.String(), nullable=False)

    # 3) CREATE/DROP INDEX CONCURRENTLY cannot run inside a transaction, so use an autocommit block.
    #    New indexes are built first, then the ones they replace are dropped,
    #    so every query always has an index to use.
    with op.get_context().autocommit_block():
        op.create_index("uq_transaction_idempotency_key", "transaction", ["idempotency_key"],
                        unique=True, postgresql_concurrently=True, if_not_exists=True)
        op.create_index("ix_transaction_sender_timestamp_id", "transaction",
                        ["sender_id", "timestamp", "id"],
                        postgresql_concurrently=True, if_not_exists=True)
        op.create_index("ix_transaction_receiver_timestamp_id", "transaction",
                        ["receiver_id", "timestamp", "id"],
                        postgresql_concurrently=True, if_not_exists=True)

        op.drop_index("ix_transaction_idempotency_key", table_name="transaction",
                      postgresql_concurrently=True, if_exists=True)
        op.drop_index("ix_transaction_sender_id", table_name="transaction",
                      postgresql_concurrently=True, if_exists=True)
        op.drop_index("ix_transaction_receiver_id", table_name="transaction",
                      postgresql_concurrently=True, if_exists=True)


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.create_index("ix_transaction_idempotency_key", "transaction", ["idempotency_key"],
                        postgresql_concurrently=True, if_not_exists=True)
        op.create_index("ix_transaction_sender_id", "transaction", ["sender_id"],
                        postgresql_concurrently=True, if_not_exists=True)
        op.create_index("ix_transaction_receiver_id", "transaction", ["receiver_id"],
                        postgresql_concurrently=True, if_not_exists=True)

        op.drop_index("uq_transaction_idempotency_key", table_name="transaction",
                      postgresql_concurrently=True, if_exists=True)
        op.drop_index("ix_transaction_sender_timestamp_id", table_name="transaction",
                      postgresql_concurrently=True, if_exists=True)
        op.drop_index("ix_transaction_receiver_timestamp_id", table_name="transaction",
                      postgresql_concurrently=True, if_exists=True)
    # NOT NULL is left in place: the column was already NOT NULL before this migration.