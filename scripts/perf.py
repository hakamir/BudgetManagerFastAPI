"""
EXPLAIN ANALYZE of the hot service calls on a synthetic dataset, to measure
performance work before and after a change.

    make perf-db                                   # once: creates budget_perf
    .venv/Scripts/python -m scripts.perf           # every scenario
    .venv/Scripts/python -m scripts.perf search -v # one scenario, full plans

The first run seeds the database (a few minutes). Every SQL statement issued by
a scenario is captured, then replayed under EXPLAIN (ANALYZE, BUFFERS).
"""
import argparse
import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event, make_url, select, text
from sqlalchemy.orm import Session

import app.models  # noqa: F401 -- registers every table on Base.metadata
from app.db.session import Base
from app.domain.periods import AnalyticsGranularity
from app.models import (
    Account,
    AccountHolder,
    Category,
    CategoryGroup,
    CategoryGroupTranslation,
    CategoryTranslation,
    User,
)
from app.models.category import CategorySource, CategoryType
from app.models.transaction import TransactionKind
from app.schemas.transaction import TransactionEntryWrite
from app.services import accounts as account_service
from app.services import analytics as analytics_service
from app.services import transactions as transaction_service

USERS = 1_000
ACCOUNTS_PER_USER = 2
SHARED_EVERY = 10  # every 10th account is also held by the next user
GROUPS = 10
CATEGORIES_PER_GROUP = 5
TRANSACTIONS = 500_000
LABELS = ["Groceries", "Rent", "Fuel", "Restaurant", "Pharmacy", "Cinema", "Bakery", "Electricity", "Internet", "Gym"]

LOCALE = "fr-FR"
PERIOD = (date(2025, 1, 1), date(2025, 12, 31))


class PerfSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    test_database_url: str
    perf_database_url: str | None = None

    @property
    def url(self):
        if self.perf_database_url:
            return make_url(self.perf_database_url)
        return make_url(self.test_database_url).set(database="budget_perf")


def seed(db: Session) -> None:
    db.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.create_all(db.connection())

    users = [User(email=f"perf{i}@example.com", password_hash="x") for i in range(USERS)]
    db.add_all(users)
    db.flush()

    accounts = []
    for index in range(USERS * ACCOUNTS_PER_USER):
        account = Account(label=f"Account {index}")
        owner = users[index // ACCOUNTS_PER_USER]
        account.holders.append(AccountHolder(user_id=owner.id))
        if index % SHARED_EVERY == 0 and index // ACCOUNTS_PER_USER + 1 < USERS:
            account.holders.append(AccountHolder(user_id=users[index // ACCOUNTS_PER_USER + 1].id))
        accounts.append(account)
    db.add_all(accounts)

    categories = []
    for g in range(GROUPS):
        group = CategoryGroup(
            type=CategoryType.EXPENSE, source=CategorySource.SYSTEM,
            translations=[CategoryGroupTranslation(locale="en-US", name=f"Group {g}"),
                          CategoryGroupTranslation(locale="fr-FR", name=f"Groupe {g}")],
        )
        for c in range(CATEGORIES_PER_GROUP):
            # Every other category has no French name, to exercise the en-US fallback.
            translations = [CategoryTranslation(locale="en-US", name=f"{LABELS[c]} category {g}")]
            if c % 2 == 0:
                translations.append(CategoryTranslation(locale="fr-FR", name=f"Catégorie {LABELS[c]} {g}"))
            categories.append(Category(group=group, source=CategorySource.SYSTEM, translations=translations))
    db.add_all(categories)
    db.flush()

    params = {
        "n": TRANSACTIONS, "labels": LABELS,
        "a0": accounts[0].id, "na": len(accounts), "c0": categories[0].id, "nc": len(categories),
    }
    db.execute(text("""
        INSERT INTO transactions (public_id, kind, currency, label, description, booked_on)
        SELECT gen_random_uuid(), 'expense', 'EUR',
               (CAST(:labels AS text[]))[1 + g % 10] || ' ' || (g % 97),
               CASE WHEN g % 3 = 0 THEN 'note ' || g END,
               DATE '2023-01-01' + (g % 1100)
        FROM generate_series(1, :n) AS g
    """), params)
    db.execute(text("""
        INSERT INTO postings (transaction_id, account_id, amount)
        SELECT id, :a0 + id % :na, -((id % 5000) + 1) / 100.0 FROM transactions
    """), params)
    db.execute(text("""
        INSERT INTO postings (transaction_id, category_id, amount)
        SELECT id, :c0 + id % :nc, ((id % 5000) + 1) / 100.0 FROM transactions
    """), params)
    db.commit()


def scenarios(db: Session) -> dict[str, Callable[[], object]]:
    # The first user holds two accounts, one of them shared with the second user.
    user_id = db.scalar(select(User.id).order_by(User.id).limit(1))
    group = db.scalar(select(CategoryGroup).order_by(CategoryGroup.id).limit(1))
    account_ids = db.scalars(
        select(Account.public_id).join(AccountHolder).where(AccountHolder.user_id == user_id).order_by(Account.id)
    ).all()
    category_ids = db.scalars(select(Category.public_id).order_by(Category.id).limit(4)).all()
    batch = [
        TransactionEntryWrite(
            kind=TransactionKind.EXPENSE, amount=Decimal("12.50"), currency="EUR", label=f"Batch {i}",
            booked_on=PERIOD[0], account_public_id=account_ids[i % len(account_ids)],
            category_public_id=category_ids[i % len(category_ids)],
        )
        for i in range(20)
    ]

    return {
        "accounts": lambda: account_service.list_accounts(db, user_id),
        "list": lambda: transaction_service.list_transactions(db, user_id, LOCALE, 50, 0),
        "search": lambda: transaction_service.search_transactions(db, user_id, "groc", LOCALE, 20, 0),
        "search3": lambda: transaction_service.search_transactions(db, user_id, "groc catég", LOCALE, 20, 0),
        "dashboard": lambda: analytics_service.get_dashboard_analytics(db, user_id, LOCALE, *PERIOD),
        "group": lambda: analytics_service.get_category_group_analytics(
            db, user_id, LOCALE, group.public_id, *PERIOD, AnalyticsGranularity.MONTH,
        ),
        "create": lambda: transaction_service.create_transactions(db, user_id, batch, LOCALE),
    }


def explain(db: Session, name: str, call: Callable[[], object], verbose: bool) -> None:
    captured: list[tuple[str, object]] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        captured.append((statement, parameters))

    call()  # warm-up: caches, lazy imports
    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        call()
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    connection = db.connection()
    total = 0.0
    print(f"\n=== {name}: {len(captured)} statement(s)")
    for index, (statement, parameters) in enumerate(captured, 1):
        head = " ".join(statement.split())[:90]
        # Writes are counted, not replayed: replaying an INSERT would duplicate its generated public_id.
        if not statement.lstrip().upper().startswith(("SELECT", "WITH")):
            print(f"[{index}] {'not explained':>34}  {head}")
            continue
        plan = [row[0] for row in connection.exec_driver_sql(
            f"EXPLAIN (ANALYZE, BUFFERS) {statement}", parameters,
        )]
        timings = {key: float(value) for key, value in re.findall(r"(Planning|Execution) Time: ([\d.]+)", "\n".join(plan))}
        total += sum(timings.values())
        print(f"[{index}] plan {timings.get('Planning', 0):7.2f} ms  exec {timings.get('Execution', 0):8.2f} ms  {head}")
        if verbose:
            print("\n".join(plan))
    print(f"--- {name}: {total:.2f} ms")
    db.rollback()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", help="scenarios to run (default: all)")
    parser.add_argument("-v", "--verbose", action="store_true", help="print full plans")
    args = parser.parse_args()

    url = PerfSettings().url
    if not url.database or not url.database.endswith("_perf"):
        raise SystemExit(f"Refusing to run against '{url.database}': the database name must end with '_perf'")

    engine = create_engine(url)
    with Session(engine) as db:
        if not db.execute(text("SELECT to_regclass('transactions')")).scalar() or not db.scalar(select(User.id).limit(1)):
            print("Seeding...")
            seed(db)
        db.execute(text("ANALYZE"))
        db.commit()

    # Same trick as the integration tests: the services' commits become savepoint releases inside a transaction
    # rolled back at the end, so scenarios that write leave the dataset unchanged.
    with engine.connect() as connection, connection.begin() as outer:
        db = Session(bind=connection, join_transaction_mode="create_savepoint")
        available = scenarios(db)
        for name in args.names or available:
            explain(db, name, available[name], args.verbose)
        db.close()
        outer.rollback()


if __name__ == "__main__":
    main()
