"""add zero income policy to sharing terms

Revision ID: f66edf122865
Revises: f113bfbd958e
Create Date: 2026-10-01 11:21:13.127447

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'f66edf122865'
down_revision: Union[str, Sequence[str], None] = 'f113bfbd958e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

policy_enum = postgresql.ENUM("reimburse", "exclude", name="sharing_zero_income_policy", create_type=False)

def upgrade() -> None:
    """Upgrade schema."""
    policy_enum.create(op.get_bind(), checkfirst=True)
    op.add_column("sharing_terms", sa.Column("zero_income_policy", policy_enum, server_default="reimburse", nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("sharing_terms", "zero_income_policy")
    policy_enum.drop(op.get_bind(), checkfirst=True)