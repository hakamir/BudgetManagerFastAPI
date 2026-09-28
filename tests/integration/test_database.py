from sqlalchemy import text

from app.models.category import CategoryType
from tests.factories import make_account, make_category, make_user


def test_pg_trgm_is_available(db):
    assert db.scalar(text("SELECT similarity('courses', 'course')")) > 0


def test_factories_build_a_consistent_graph(db):
    user = make_user(db)
    account = make_account(db, user)
    category = make_category(db)

    assert account.holders[0].user_id == user.id
    assert category.group.type is CategoryType.EXPENSE
    assert category.owner_id is None
