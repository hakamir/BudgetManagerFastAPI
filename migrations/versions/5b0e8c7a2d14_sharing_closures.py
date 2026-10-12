"""sharing closures

Revision ID: 5b0e8c7a2d14
Revises: 044ef317e542
Create Date: 2026-10-12 23:06:35.825753

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5b0e8c7a2d14'
down_revision: Union[str, Sequence[str], None] = '044ef317e542'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CLOSURE_STATUS = ("pending", "suspended", "completed", "cancelled")
REMAINDER_POLICY = ("carry", "waive")


def _ensure_no_settlements() -> None:
    # The settlement tables were a model without any logic: nothing can be carried over to the new shape.
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM sharing_settlements)")).scalar():
        raise RuntimeError("sharing_settlements is not empty: its rows cannot be moved to a closure")


def upgrade() -> None:
    _ensure_no_settlements()
    bind = op.get_bind()

    postgresql.ENUM(*CLOSURE_STATUS, name="sharing_closure_status").create(bind, checkfirst=True)
    postgresql.ENUM(*REMAINDER_POLICY, name="sharing_remainder_policy").create(bind, checkfirst=True)

    op.create_table(
        "sharing_closures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("public_id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("status", postgresql.ENUM(*CLOSURE_STATUS, name="sharing_closure_status", create_type=False),
                  server_default="pending", nullable=False),
        sa.Column("remainder_policy",
                  postgresql.ENUM(*REMAINDER_POLICY, name="sharing_remainder_policy", create_type=False),
                  server_default="carry", nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["sharing_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["sharing_group_members.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("group_id", "id", name="uq_sharing_closures_group_id_id"),
    )
    # One closure at a time per group.
    op.create_index(
        "uq_sharing_closures_one_active", "sharing_closures", ["group_id"], unique=True,
        postgresql_where=sa.text("status IN ('pending', 'suspended')"),
    )

    op.create_table(
        "sharing_closure_confirmations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("closure_id", sa.Integer(), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["closure_id"], ["sharing_closures.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["sharing_group_members.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("closure_id", "member_id", name="uq_sharing_closure_conf_closure_member"),
    )

    # The closure that claimed a period. MATCH SIMPLE + SET NULL (column) like the other composite FKs to the
    # periods: losing the closure frees the period, never the group.
    op.add_column("sharing_periods", sa.Column("closure_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_sharing_periods_closure", "sharing_periods", "sharing_closures",
        ["group_id", "closure_id"], ["group_id", "id"],
        ondelete="SET NULL (closure_id)", match="SIMPLE",
    )
    op.create_index(
        "ix_sharing_periods_closure_id", "sharing_periods", ["closure_id"],
        postgresql_where=sa.text("closure_id IS NOT NULL"),
    )

    # Snapshot: residual = net - settled = carried out + waived. A closed period has no row yet (nothing can be
    # closed before this migration), the backfill only keeps the CHECK honest if one was written by hand.
    op.add_column("sharing_period_balances", sa.Column(
        "carried_out_amount", sa.Numeric(18, 4), server_default="0", nullable=False))
    op.add_column("sharing_period_balances", sa.Column(
        "waived_amount", sa.Numeric(18, 4), server_default="0", nullable=False))
    op.execute(
        "UPDATE sharing_period_balances "
        "SET carried_out_amount = paid_amount - due_amount + carried_in_amount - settled_amount"
    )
    op.create_check_constraint(
        "ck_sharing_period_balances_residual", "sharing_period_balances",
        "paid_amount - due_amount + carried_in_amount - settled_amount = carried_out_amount + waived_amount",
    )
    op.create_check_constraint(
        "ck_sharing_period_balances_one_outcome", "sharing_period_balances",
        "carried_out_amount = 0 OR waived_amount = 0",
    )

    # A settlement belongs to a closure (which covers one or several periods), no longer to one period. The
    # confirmations move up to the closure. Several transfers of the same pair are allowed.
    op.drop_table("sharing_settlement_confirmations")
    op.drop_index("uq_sharing_settlements_active_pair", table_name="sharing_settlements")
    op.drop_index("ix_sharing_settlements_period_id", table_name="sharing_settlements")
    op.drop_column("sharing_settlements", "period_id")
    op.add_column("sharing_settlements", sa.Column("closure_id", sa.Integer(), nullable=False))
    op.create_foreign_key(
        "sharing_settlements_closure_id_fkey", "sharing_settlements", "sharing_closures",
        ["closure_id"], ["id"], ondelete="CASCADE",
    )
    op.create_index("ix_sharing_settlements_closure_id", "sharing_settlements", ["closure_id"])


def downgrade() -> None:
    # Lossy: closures, their confirmations and the new snapshot columns are dropped.
    _ensure_no_settlements()

    op.drop_index("ix_sharing_settlements_closure_id", table_name="sharing_settlements")
    op.drop_column("sharing_settlements", "closure_id")
    op.add_column("sharing_settlements", sa.Column("period_id", sa.Integer(), nullable=False))
    op.create_foreign_key(
        "sharing_settlements_period_id_fkey", "sharing_settlements", "sharing_periods",
        ["period_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_index("ix_sharing_settlements_period_id", "sharing_settlements", ["period_id"])
    op.create_index(
        "uq_sharing_settlements_active_pair", "sharing_settlements", ["period_id", "from_member_id", "to_member_id"],
        unique=True, postgresql_where=sa.text("status IN ('requested', 'awaiting_confirmation')"),
    )
    op.create_table(
        "sharing_settlement_confirmations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("settlement_id", sa.Integer(), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["settlement_id"], ["sharing_settlements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["sharing_group_members.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("settlement_id", "member_id", name="uq_sharing_settlement_conf_settlement_member"),
    )

    op.drop_constraint("ck_sharing_period_balances_one_outcome", "sharing_period_balances", type_="check")
    op.drop_constraint("ck_sharing_period_balances_residual", "sharing_period_balances", type_="check")
    op.drop_column("sharing_period_balances", "waived_amount")
    op.drop_column("sharing_period_balances", "carried_out_amount")

    op.drop_index("ix_sharing_periods_closure_id", table_name="sharing_periods")
    op.drop_constraint("fk_sharing_periods_closure", "sharing_periods", type_="foreignkey")
    op.drop_column("sharing_periods", "closure_id")

    op.drop_table("sharing_closure_confirmations")
    op.drop_index("uq_sharing_closures_one_active", table_name="sharing_closures")
    op.drop_table("sharing_closures")
    postgresql.ENUM(name="sharing_remainder_policy").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="sharing_closure_status").drop(op.get_bind(), checkfirst=True)
