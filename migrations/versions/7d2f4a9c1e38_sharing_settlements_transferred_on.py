"""sharing settlements transferred on

Revision ID: 7d2f4a9c1e38
Revises: 5b0e8c7a2d14
Create Date: 2026-10-14 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '7d2f4a9c1e38'
down_revision: Union[str, Sequence[str], None] = '5b0e8c7a2d14'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The date the transfer has on the members' real bank accounts, given when the debtor declares it. Nothing
    # writes settlements before this revision; the backfill only keeps a hand-made row valid.
    op.add_column("sharing_settlements", sa.Column("transferred_on", sa.Date(), nullable=True))
    op.execute("UPDATE sharing_settlements SET transferred_on = created_at::date")
    op.alter_column("sharing_settlements", "transferred_on", nullable=False)

    # A cancelled settlement leaves an ordinary transaction that its owners may delete: the link is cleared then.
    # A live settlement cannot lose it: the application locks the transaction and the CHECK refuses the row.
    op.drop_constraint("sharing_settlements_transaction_id_fkey", "sharing_settlements", type_="foreignkey")
    op.create_foreign_key(
        "sharing_settlements_transaction_id_fkey", "sharing_settlements", "transactions",
        ["transaction_id"], ["id"], ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("sharing_settlements_transaction_id_fkey", "sharing_settlements", type_="foreignkey")
    op.create_foreign_key(
        "sharing_settlements_transaction_id_fkey", "sharing_settlements", "transactions",
        ["transaction_id"], ["id"], ondelete="RESTRICT",
    )
    op.drop_column("sharing_settlements", "transferred_on")
