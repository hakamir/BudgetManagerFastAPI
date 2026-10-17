"""drop the settled period status

Revision ID: 3c9e5b1d7a42
Revises: 7d2f4a9c1e38
Create Date: 2026-10-16 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '3c9e5b1d7a42'
down_revision: Union[str, Sequence[str], None] = '7d2f4a9c1e38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nothing writes `settled` anymore (decision 54): a hand-made row is folded into `closed`.
    op.execute("UPDATE sharing_periods SET status = 'closed' WHERE status = 'settled'")
    # PostgreSQL cannot drop an enum value: the type is rebuilt. The default depends on the old type, so it goes
    # first and comes back last. No index or CHECK refers to the column (verified in the models and migrations).
    op.execute("ALTER TABLE sharing_periods ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE sharing_period_status RENAME TO sharing_period_status_old")
    op.execute("CREATE TYPE sharing_period_status AS ENUM ('open', 'closed')")
    op.execute(
        "ALTER TABLE sharing_periods ALTER COLUMN status TYPE sharing_period_status "
        "USING status::text::sharing_period_status"
    )
    op.execute("ALTER TABLE sharing_periods ALTER COLUMN status SET DEFAULT 'open'")
    op.execute("DROP TYPE sharing_period_status_old")
    op.drop_column("sharing_periods", "settled_at")


def downgrade() -> None:
    op.add_column("sharing_periods", sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("ALTER TABLE sharing_periods ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE sharing_period_status RENAME TO sharing_period_status_old")
    op.execute("CREATE TYPE sharing_period_status AS ENUM ('open', 'closed', 'settled')")
    op.execute(
        "ALTER TABLE sharing_periods ALTER COLUMN status TYPE sharing_period_status "
        "USING status::text::sharing_period_status"
    )
    op.execute("ALTER TABLE sharing_periods ALTER COLUMN status SET DEFAULT 'open'")
    op.execute("DROP TYPE sharing_period_status_old")
