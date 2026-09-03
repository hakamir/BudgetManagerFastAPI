"""add account initial balance

Revision ID: b7c4a1e92f30
Revises: 2e31766d3da5
Create Date: 2026-09-02 17:10:00.000000

The balance an account already had when it entered the app. Kept as a column
rather than an opening transaction: a posting needs an account or a category as
its counterparty, and the only plausible category type is income, which would
count the user's pre-existing money as earnings in every income aggregate.

Signed, with no positivity check: a credit card or an overdraft starts negative.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c4a1e92f30'
down_revision: Union[str, Sequence[str], None] = '2e31766d3da5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'accounts',
        sa.Column('initial_balance', sa.Numeric(precision=18, scale=4), server_default='0', nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('accounts', 'initial_balance')
