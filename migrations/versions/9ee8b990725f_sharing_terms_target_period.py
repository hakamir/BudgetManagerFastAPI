"""sharing terms target period

Revision ID: 9ee8b990725f
Revises: e816f09e7640
Create Date: 2026-10-06 10:48:30.870844

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9ee8b990725f'
down_revision: Union[str, Sequence[str], None] = 'e816f09e7640'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # period_only: rules that govern one past period only (never the group's reference rules).
    # target_period_id: the period a proposal aims at. MATCH SIMPLE + SET NULL (column) like the other
    # composite FKs to sharing_periods: deleting the period clears the target, never the group.
    op.add_column(
        "sharing_terms",
        sa.Column("period_only", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("sharing_terms", sa.Column("target_period_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_sharing_terms_target_period", "sharing_terms", "sharing_periods",
        ["group_id", "target_period_id"], ["group_id", "id"],
        ondelete="SET NULL (target_period_id)", match="SIMPLE",
    )
    op.create_index(
        "ix_sharing_terms_target_period_id", "sharing_terms", ["target_period_id"],
        postgresql_where=sa.text("target_period_id IS NOT NULL"),
    )

    # One accepted line per (group, effective_from) among the group's rules, and another one among the
    # rules of a single period: a period-only rule may share its date with a group rule.
    op.drop_index("uq_sharing_terms_accepted_effective_from", table_name="sharing_terms")
    op.create_index(
        "uq_sharing_terms_accepted_effective_from", "sharing_terms", ["group_id", "effective_from"], unique=True,
        postgresql_where=sa.text("status = 'accepted' AND NOT period_only"),
    )
    op.create_index(
        "uq_sharing_terms_accepted_period_only", "sharing_terms", ["group_id", "effective_from"], unique=True,
        postgresql_where=sa.text("status = 'accepted' AND period_only"),
    )

    # Pending proposals predate targets: aim them at the open period they start with. One that matches
    # no period keeps a NULL target and is cancelled as outdated by the next proposal or vote.
    op.execute("""
               UPDATE sharing_terms t
               SET target_period_id = p.id FROM sharing_periods p
               WHERE t.status = 'pending'
                 AND p.group_id = t.group_id
                 AND p.status = 'open'
                 AND p.starts_on = t.effective_from
               """)


def downgrade() -> None:
    # Lossy: period-only rules cannot exist before this revision. Their accepted and pending rows are
    # cancelled (the periods that use them keep reading them).
    op.drop_index("uq_sharing_terms_accepted_period_only", table_name="sharing_terms")
    op.execute("""
               UPDATE sharing_terms
               SET status = 'cancelled'
               WHERE period_only
                 AND status IN ('accepted', 'pending')
               """)
    op.drop_index("uq_sharing_terms_accepted_effective_from", table_name="sharing_terms")
    op.create_index(
        "uq_sharing_terms_accepted_effective_from", "sharing_terms", ["group_id", "effective_from"], unique=True,
        postgresql_where=sa.text("status = 'accepted'"),
    )

    op.drop_index("ix_sharing_terms_target_period_id", table_name="sharing_terms")
    op.drop_constraint("fk_sharing_terms_target_period", "sharing_terms", type_="foreignkey")
    op.drop_column("sharing_terms", "target_period_id")
    op.drop_column("sharing_terms", "period_only")