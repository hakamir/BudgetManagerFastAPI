"""add sharing income allocations

Revision ID: f113bfbd958e
Revises: a8995413d1b1
Create Date: 2026-10-01 10:41:18.691569

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f113bfbd958e'
down_revision: Union[str, Sequence[str], None] = 'a8995413d1b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "sharing_income_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("public_id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_sharing_income_alloc_positive"),
        sa.ForeignKeyConstraint(["group_id"], ["sharing_groups.id"],
                                name="fk_sharing_income_alloc_group", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["sharing_group_members.id"],
                                name="fk_sharing_income_alloc_member", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"],
                                name="fk_sharing_income_alloc_transaction", ondelete="CASCADE"),
        sa.UniqueConstraint("public_id", name="uq_sharing_income_alloc_public_id"),
        sa.UniqueConstraint("group_id", "transaction_id", name="uq_sharing_income_alloc_group_transaction"),
    )
    op.create_index("ix_sharing_income_alloc_group_member", "sharing_income_allocations", ["group_id", "member_id"])
    op.create_index("ix_sharing_income_alloc_transaction_id", "sharing_income_allocations", ["transaction_id"])



def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_sharing_income_alloc_transaction_id", table_name="sharing_income_allocations")
    op.drop_index("ix_sharing_income_alloc_group_member", table_name="sharing_income_allocations")
    op.drop_table("sharing_income_allocations")
