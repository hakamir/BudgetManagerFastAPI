"""only expenses can belong to a sharing group

Revision ID: 3199070cfb5a
Revises: f66edf122865
Create Date: 2026-10-01 11:47:22.666239

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3199070cfb5a'
down_revision: Union[str, Sequence[str], None] = 'f66edf122865'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_transactions_sharing_not_transfer", "transactions", type_="check")
    op.create_check_constraint(
        "ck_transactions_sharing_expense_only", "transactions",
        "sharing_group_id IS NULL OR kind = 'expense'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_transactions_sharing_expense_only", "transactions", type_="check")
    op.create_check_constraint(
        "ck_transactions_sharing_not_transfer", "transactions",
        "sharing_group_id IS NULL OR kind <> 'transfer'",
    )