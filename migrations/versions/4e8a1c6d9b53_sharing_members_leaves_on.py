"""sharing members leaves on

Revision ID: 4e8a1c6d9b53
Revises: 3c9e5b1d7a42
Create Date: 2026-10-17 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '4e8a1c6d9b53'
down_revision: Union[str, Sequence[str], None] = '3c9e5b1d7a42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Last day of the period the member leaves after: set when the member asks to leave, cleared when the closure
    # of that period turns the member to LEFT. Only an active member can be leaving.
    op.add_column("sharing_group_members", sa.Column("leaves_on", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_sharing_members_leaves_on_active", "sharing_group_members", "leaves_on IS NULL OR status = 'active'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_sharing_members_leaves_on_active", "sharing_group_members", type_="check")
    op.drop_column("sharing_group_members", "leaves_on")
