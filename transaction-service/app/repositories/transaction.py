from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, tuple_, union_all
from sqlalchemy.orm import aliased
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from typing import Optional
from app.models.transaction import Transaction
from app.core.exceptions import AppException, DuplicateTransactionException
from app.core.pagination import paginate, read_cursor


class TransactionRepository:
    """Handles database operations for transactions"""
    
    async def create(self, db: AsyncSession, transaction: Transaction) -> Transaction:
        """Create a new transaction"""
        idempotency_key = transaction.idempotency_key
        try:
            db.add(transaction)
            await db.commit()
            await db.refresh(transaction)
            return transaction
        except IntegrityError as e:
            await db.rollback()
            # Two identical requests raced past the pre-check; the unique index let only one in.
            if "uq_transaction_idempotency_key" in str(e.orig):
                raise DuplicateTransactionException(idempotency_key)
            raise AppException("Transaction creation failed: constraint violation", status_code=409)
        except SQLAlchemyError as e:
            await db.rollback()
            raise AppException(f"Database error creating transaction: {str(e)}", status_code=500)
    
    async def get_by_id(self, db: AsyncSession, transaction_id: str) -> Optional[Transaction]:
        """Get transaction by ID"""
        try:
            stmt = select(Transaction).where(Transaction.id == transaction_id)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except SQLAlchemyError as e:
            raise AppException(f"Database error fetching transaction: {str(e)}", status_code=500)
    
    async def get_by_idempotency_key(self, db: AsyncSession, idempotency_key: str) -> Optional[Transaction]:
        """Get transaction by idempotency key"""
        try:
            stmt = select(Transaction).where(Transaction.idempotency_key == idempotency_key)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except SQLAlchemyError as e:
            raise AppException(f"Database error fetching transaction: {str(e)}", status_code=500)
    
    async def get_by_user(self, db: AsyncSession, user_id: str, limit: int, cursor: str | None):
        try:
            def branch(*conditions):
                stmt = select(Transaction).where(*conditions)
                if cursor:
                    stmt = stmt.where(tuple_(Transaction.timestamp, Transaction.id) < tuple_(*read_cursor(cursor)))
                return stmt.order_by(Transaction.timestamp.desc(), Transaction.id.desc()).limit(limit + 1)

            sent = branch(Transaction.sender_id == user_id)
            received = branch(Transaction.receiver_id == user_id, Transaction.sender_id != user_id)
            t = aliased(Transaction, union_all(sent, received).subquery())
            return await paginate(db, select(t), t.timestamp, t.id, limit, cursor)
        except SQLAlchemyError as e:
            raise AppException(f"Database error fetching user transactions: {str(e)}", status_code=500)
    
    async def update(self, db: AsyncSession, transaction: Transaction) -> Transaction:
        """Update transaction"""
        try:
            await db.commit()
            await db.refresh(transaction)
            return transaction
        except SQLAlchemyError as e:
            await db.rollback()
            raise AppException(f"Database error updating transaction: {str(e)}", status_code=500)
    
transaction_repository = TransactionRepository()