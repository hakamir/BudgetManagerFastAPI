"""add transaction search index

Revision ID: a4e40dfaa5d9
Revises: f2ebcf81fa9f
Create Date: 2026-08-28 10:16:59.059971

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4e40dfaa5d9'
down_revision: Union[str, Sequence[str], None] = 'f2ebcf81fa9f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.execute(
        "CREATE INDEX ix_transactions_label_trgm "
        "ON transactions USING gin (label gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_transactions_description_trgm "
        "ON transactions USING gin (description gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_category_translations_name_trgm "
        "ON category_translations USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_category_group_translations_name_trgm "
        "ON category_group_translations USING gin (name gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_category_group_translations_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_category_translations_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_transactions_description_trgm")
    op.execute("DROP INDEX IF EXISTS ix_transactions_label_trgm")