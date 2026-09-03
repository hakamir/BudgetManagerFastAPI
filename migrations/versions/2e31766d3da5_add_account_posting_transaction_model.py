"""add-account-posting-transaction-model

Revision ID: 2e31766d3da5
Revises: a4e40dfaa5d9
Create Date: 2026-09-02 16:04:43.956065

Introduces accounts and a posting-based transaction model.

Transactions no longer carry an amount, a category or an owner. Each transaction
now owns a set of postings, each one a signed amount charged to an account or to
a category, summing to zero across the transaction.

No data migration: this revision assumes `transactions` and `users` are empty
and drops their columns outright. It cannot be replayed against a populated
database -- backfilling would require inventing a default account per user, then
splitting each old row into two postings.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '2e31766d3da5'
down_revision: Union[str, Sequence[str], None] = 'a4e40dfaa5d9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TRANSACTION_KIND = sa.Enum('expense', 'income', 'transfer', name='transaction_kind')


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'accounts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('public_id', sa.UUID(), nullable=False),
        sa.Column('label', sa.String(length=120), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='EUR', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('public_id'),
    )

    op.create_table(
        'account_holders',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('account_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('account_id', 'user_id', name='uq_account_holder'),
    )
    op.create_index('ix_account_holders_user_id', 'account_holders', ['user_id'])

    op.create_table(
        'postings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('transaction_id', sa.Integer(), nullable=False),
        sa.Column('account_id', sa.Integer(), nullable=True),
        sa.Column('category_id', sa.Integer(), nullable=True),
        sa.Column('attributed_to_id', sa.Integer(), nullable=True),
        sa.Column('amount', sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='EUR', nullable=False),
        sa.CheckConstraint(
            '(account_id IS NOT NULL) <> (category_id IS NOT NULL)',
            name='ck_posting_account_xor_category',
        ),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['attributed_to_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_postings_transaction_id', 'postings', ['transaction_id'])
    op.create_index('ix_postings_account_transaction', 'postings', ['account_id', 'transaction_id'])
    op.create_index('ix_postings_category_id', 'postings', ['category_id'])

    # Created explicitly rather than as a side effect of add_column, which does
    # not reliably emit CREATE TYPE. checkfirst makes it a no-op if it exists.
    TRANSACTION_KIND.create(op.get_bind(), checkfirst=True)

    op.add_column('transactions', sa.Column('created_by_id', sa.Integer(), nullable=True))
    # NOT NULL with no server_default only works because the table is empty.
    op.add_column(
        'transactions',
        sa.Column('kind', postgresql.ENUM(name='transaction_kind', create_type=False), nullable=False),
    )
    op.create_foreign_key(
        'fk_transactions_created_by_id', 'transactions', 'users',
        ['created_by_id'], ['id'], ondelete='SET NULL',
    )

    # Amount, category and ownership all move to postings.
    op.drop_index('ix_transactions_owner_booked_on', table_name='transactions')
    op.drop_constraint('transactions_category_id_fkey', 'transactions', type_='foreignkey')
    op.drop_constraint('transactions_owner_id_fkey', 'transactions', type_='foreignkey')
    op.drop_constraint('ck_transaction_amount_positive', 'transactions', type_='check')
    op.drop_column('transactions', 'category_id')
    op.drop_column('transactions', 'owner_id')
    op.drop_column('transactions', 'amount')

    op.create_index('ix_transactions_booked_on', 'transactions', ['booked_on'])
    op.create_index('ix_transactions_created_by_id', 'transactions', ['created_by_id'])

    # The four gin/trgm indexes from a4e40dfaa5d9 are deliberately left alone.
    # Autogenerate proposed dropping them because they were created in raw SQL and
    # were absent from the models; they are now declared in __table_args__.


def downgrade() -> None:
    """Downgrade schema.

    Restores the shape of the old schema, not its data: the postings are dropped
    and there is no way to reconstruct an amount, a category or an owner from
    them here. Only safe on an empty database.
    """
    op.drop_index('ix_transactions_created_by_id', table_name='transactions')
    op.drop_index('ix_transactions_booked_on', table_name='transactions')

    op.add_column('transactions', sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False))
    op.add_column('transactions', sa.Column('owner_id', sa.Integer(), nullable=False))
    op.add_column('transactions', sa.Column('category_id', sa.Integer(), nullable=False))
    op.create_check_constraint('ck_transaction_amount_positive', 'transactions', 'amount > 0')
    op.create_foreign_key(
        'transactions_owner_id_fkey', 'transactions', 'users',
        ['owner_id'], ['id'], ondelete='CASCADE',
    )
    op.create_foreign_key(
        'transactions_category_id_fkey', 'transactions', 'categories',
        ['category_id'], ['id'], ondelete='RESTRICT',
    )
    op.create_index('ix_transactions_owner_booked_on', 'transactions', ['owner_id', 'booked_on'])

    op.drop_constraint('fk_transactions_created_by_id', 'transactions', type_='foreignkey')
    op.drop_column('transactions', 'kind')
    op.drop_column('transactions', 'created_by_id')
    TRANSACTION_KIND.drop(op.get_bind(), checkfirst=True)

    op.drop_index('ix_postings_category_id', table_name='postings')
    op.drop_index('ix_postings_account_transaction', table_name='postings')
    op.drop_index('ix_postings_transaction_id', table_name='postings')
    op.drop_table('postings')

    op.drop_index('ix_account_holders_user_id', table_name='account_holders')
    op.drop_table('account_holders')

    op.drop_table('accounts')
