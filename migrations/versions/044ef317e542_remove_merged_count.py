"""remove merged count

Revision ID: 044ef317e542
Revises: 9feedf9d0d7e
Create Date: 2026-10-07 11:30:46.126213

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '044ef317e542'
down_revision: Union[str, Sequence[str], None] = '9feedf9d0d7e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column('sharing_periods', 'merged_count')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('sharing_periods', sa.Column('merged_count', sa.SMALLINT(), server_default=sa.text("'1'::smallint"), autoincrement=False, nullable=False))
    op.create_check_constraint("ck_sharing_periods_merged_count", "sharing_periods", "merged_count >= 1")
