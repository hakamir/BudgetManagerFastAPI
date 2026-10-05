"""sharing drop declared income from terms shares

Revision ID: e816f09e7640
Revises: a6867d6f0175
Create Date: 2026-10-05 23:09:43.775135

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e816f09e7640'
down_revision: Union[str, Sequence[str], None] = 'a6867d6f0175'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Incomes are no longer frozen in the rules: an income_prorata split weighs the incomes allocated to each
    # period (sharing_income_allocations.period_id).
    op.drop_constraint("ck_sharing_terms_shares_income", "sharing_terms_shares", type_="check")
    op.drop_column("sharing_terms_shares", "declared_income")


def downgrade() -> None:
    # Lossy: the frozen incomes are gone. Rules created for income_prorata come back with a NULL income, which
    # the former code read as "no income" (an equal split).
    op.add_column("sharing_terms_shares", sa.Column("declared_income", sa.Numeric(18, 4), nullable=True))
    op.create_check_constraint(
        "ck_sharing_terms_shares_income", "sharing_terms_shares", "declared_income IS NULL OR declared_income >= 0",
    )