"""sharing: nullable pediods, merged periods, per-period income allocations

Revision ID: a6867d6f0175
Revises: 3199070cfb5a
Create Date: 2026-10-05 10:12:42.114223

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6867d6f0175'
down_revision: Union[str, Sequence[str], None] = '3199070cfb5a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Merged periods: how many periods the row aggregates.
    op.add_column(
        "sharing_periods",
        sa.Column("merged_count", sa.SmallInteger(), server_default="1", nullable=False),
    )
    op.create_check_constraint("ck_sharing_periods_merged_count", "sharing_periods", "merged_count >= 1")

    # Transactions: a shared expense may have a group and no period. MATCH SIMPLE skips the check when a
    # column is NULL; SET NULL (column) clears the period only, never the group (PostgreSQL >= 15).
    op.drop_constraint("fk_transactions_sharing_period", "transactions", type_="foreignkey")
    op.create_foreign_key(
        "fk_transactions_sharing_period", "transactions", "sharing_periods",
        ["sharing_group_id", "sharing_period_id"], ["group_id", "id"],
        ondelete="SET NULL (sharing_period_id)", match="SIMPLE",
    )
    op.create_check_constraint(
        "ck_transactions_sharing_period_needs_group", "transactions",
        "sharing_period_id IS NULL OR sharing_group_id IS NOT NULL",
    )

    # Income allocations: attached to a period, like expenses. group_id is NOT NULL, so no CHECK is needed.
    op.add_column("sharing_income_allocations", sa.Column("period_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_sharing_income_alloc_period", "sharing_income_allocations", "sharing_periods",
        ["group_id", "period_id"], ["group_id", "id"],
        ondelete="SET NULL (period_id)", match="SIMPLE",
    )
    op.create_index(
        "ix_sharing_income_alloc_period_id", "sharing_income_allocations", ["period_id"],
        postgresql_where=sa.text("period_id IS NOT NULL"),
    )
    # Backfill with the booking rule: the open period containing the income date, else the oldest open
    # period when the income is older than it. Anything else stays NULL (attached when a period covers it).
    op.execute("""
               UPDATE sharing_income_allocations a
               SET period_id = p.id FROM transactions t, sharing_periods p
               WHERE t.id = a.transaction_id
                 AND p.group_id = a.group_id
                 AND p.status = 'open'
                 AND t.booked_on BETWEEN p.starts_on
                 AND p.ends_on
               """)
    op.execute("""
               UPDATE sharing_income_allocations a
               SET period_id = (SELECT p.id
                                FROM sharing_periods p
                                WHERE p.group_id = a.group_id
                                  AND p.status = 'open'
                                ORDER BY p.starts_on
                                LIMIT 1) FROM transactions t
               WHERE t.id = a.transaction_id
                 AND a.period_id IS NULL
                 AND t.booked_on
                   < (
                   SELECT MIN(p.starts_on) FROM sharing_periods p
                   WHERE p.group_id = a.group_id
                 AND p.status = 'open'
                   )
               """)

    # Settlements: unconfirmed requests stay unique per (period, debtor, creditor); confirmed settlements
    # add up freely, so a merge can move them onto the surviving period.
    op.drop_index("uq_sharing_settlements_active_pair", table_name="sharing_settlements")
    op.create_index(
        "uq_sharing_settlements_active_pair", "sharing_settlements",
        ["period_id", "from_member_id", "to_member_id"], unique=True,
        postgresql_where=sa.text("status IN ('requested', 'awaiting_confirmation')"),
    )


def downgrade() -> None:
    op.drop_index("uq_sharing_settlements_active_pair", table_name="sharing_settlements")
    op.create_index(
        "uq_sharing_settlements_active_pair", "sharing_settlements",
        ["period_id", "from_member_id", "to_member_id"], unique=True,
        postgresql_where=sa.text("status <> 'cancelled'"),
    )

    op.drop_index("ix_sharing_income_alloc_period_id", table_name="sharing_income_allocations")
    op.drop_constraint("fk_sharing_income_alloc_period", "sharing_income_allocations", type_="foreignkey")
    op.drop_column("sharing_income_allocations", "period_id")

    # Lossy: MATCH FULL forbids a group without a period, so such expenses are unlinked (payer included).
    op.drop_constraint("ck_transactions_sharing_period_needs_group", "transactions", type_="check")
    op.execute("""
               UPDATE postings
               SET attributed_to_id = NULL
               WHERE account_id IS NOT NULL
                 AND transaction_id IN (SELECT id
                                        FROM transactions
                                        WHERE sharing_group_id IS NOT NULL
                                          AND sharing_period_id IS NULL)
               """)
    op.execute("""
               UPDATE transactions
               SET sharing_group_id = NULL
               WHERE sharing_group_id IS NOT NULL
                 AND sharing_period_id IS NULL
               """)
    op.drop_constraint("fk_transactions_sharing_period", "transactions", type_="foreignkey")
    op.create_foreign_key(
        "fk_transactions_sharing_period", "transactions", "sharing_periods",
        ["sharing_group_id", "sharing_period_id"], ["group_id", "id"],
        ondelete="RESTRICT", match="FULL",
    )

    op.drop_constraint("ck_sharing_periods_merged_count", "sharing_periods", type_="check")
    op.drop_column("sharing_periods", "merged_count")
