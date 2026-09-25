"""add-status-to-account

Revision ID: ff7313d01a24
Revises: c40b374dea87
Create Date: 2026-09-25 09:34:39.399868

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'ff7313d01a24'
down_revision: Union[str, Sequence[str], None] = 'c40b374dea87'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    account_status = sa.Enum("active", "archived", name="account_status")
    account_status.create(op.get_bind(), checkfirst=True)
    op.add_column("accounts", sa.Column("status", account_status, nullable=False, server_default="active"))
    op.add_column("accounts", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("accounts", "archived_at")
    op.drop_column("accounts", "status")
    account_status = sa.Enum("active", "archived", name="account_status")
    account_status.drop(op.get_bind(), checkfirst=True)
