"""unify-currency-to-recurring-transaction-and-change-amount-to-sign-in-posting

Revision ID: c40b374dea87
Revises: c0949593c785
Create Date: 2026-09-24 14:45:21.140095

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c40b374dea87'
down_revision: Union[str, Sequence[str], None] = 'c0949593c785'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('recurring_transactions', sa.Column('currency', sa.String(length=3), nullable=True))
    op.execute("""
        UPDATE recurring_transactions rt
        SET currency = sub.currency
        FROM (
            SELECT DISTINCT ON (recurring_transaction_id)
                recurring_transaction_id, currency
            FROM recurring_transaction_revisions
            ORDER BY recurring_transaction_id, effective_from ASC
        ) sub
        WHERE sub.recurring_transaction_id = rt.id
    """)
    op.execute("UPDATE recurring_transactions SET currency = 'EUR' WHERE currency IS NULL")
    op.alter_column('recurring_transactions', 'currency', nullable=False, server_default='EUR')
    op.add_column('recurring_postings', sa.Column('sign', sa.SmallInteger(), nullable=True))
    op.execute("""
        UPDATE recurring_postings
        SET sign = CASE WHEN amount >= 0 THEN 1 ELSE -1 END
    """)
    op.alter_column('recurring_postings', 'sign', nullable=False)
    op.create_check_constraint(
        'ck_recurring_posting_sign_valid', 'recurring_postings', 'sign IN (-1, 1)'
    )
    op.drop_column('recurring_postings', 'currency')
    op.drop_column('recurring_postings', 'amount')
    op.drop_column('recurring_transaction_revisions', 'currency')
    op.create_index(
        'ix_recurring_revisions_recurring_id_effective_from',
        'recurring_transaction_revisions',
        ['recurring_transaction_id', 'effective_from'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_recurring_revisions_recurring_id_effective_from',
                   table_name='recurring_transaction_revisions')
    op.add_column(
        'recurring_transaction_revisions',
        sa.Column('currency', sa.VARCHAR(length=3), nullable=True),
    )
    op.execute("""
        UPDATE recurring_transaction_revisions rev
        SET currency = rt.currency
        FROM recurring_transactions rt
        WHERE rt.id = rev.recurring_transaction_id
    """)
    op.alter_column(
        'recurring_transaction_revisions', 'currency',
        nullable=False, server_default=sa.text("'EUR'::character varying"),
    )
    op.add_column('recurring_postings', sa.Column('amount', sa.NUMERIC(precision=18, scale=4), nullable=True))
    op.add_column(
        'recurring_postings',
        sa.Column('currency', sa.VARCHAR(length=3), nullable=True),
    )
    op.execute("""
        UPDATE recurring_postings rp
        SET amount = rp.sign * current_rev.amount,
            currency = rt.currency
        FROM recurring_transactions rt
        JOIN LATERAL (
            SELECT amount
            FROM recurring_transaction_revisions
            WHERE recurring_transaction_id = rt.id
            ORDER BY effective_from DESC
            LIMIT 1
        ) current_rev ON true
        WHERE rt.id = rp.recurring_transaction_id
    """)
    op.alter_column('recurring_postings', 'amount', nullable=False)
    op.alter_column(
        'recurring_postings', 'currency',
        nullable=False, server_default=sa.text("'EUR'::character varying"),
    )
    op.drop_constraint('ck_recurring_posting_sign_valid', 'recurring_postings', type_='check')
    op.drop_column('recurring_postings', 'sign')
    op.drop_column('recurring_transactions', 'currency')