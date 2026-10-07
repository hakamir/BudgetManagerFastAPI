"""drop period length from sharing terms

Revision ID: 9feedf9d0d7e
Revises: 9ee8b990725f
Create Date: 2026-10-07 11:11:23.728660

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '9feedf9d0d7e'
down_revision: Union[str, Sequence[str], None] = '9ee8b990725f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_sharing_terms_period_max_one_year", "sharing_terms", type_="check")
    op.drop_column("sharing_terms", "period_count")
    op.drop_column("sharing_terms", "period_unit")
    postgresql.ENUM(name="sharing_period_unit").drop(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    # Lossy: every row goes back to the monthly default, the only length that exists since the rules lost theirs.
    period_unit = postgresql.ENUM("day", "week", "month", name="sharing_period_unit")
    period_unit.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "sharing_terms",
        sa.Column(
            "period_unit", postgresql.ENUM(name="sharing_period_unit", create_type=False),
            server_default="month", nullable=False,
        ),
    )
    op.add_column("sharing_terms", sa.Column("period_count", sa.Integer(), server_default="1", nullable=False))
    op.create_check_constraint(
        "ck_sharing_terms_period_max_one_year", "sharing_terms",
        "period_count > 0 AND ("
        "(period_unit = 'day' AND period_count <= 365) OR "
        "(period_unit = 'week' AND period_count <= 52) OR "
        "(period_unit = 'month' AND period_count <= 12))",
    )