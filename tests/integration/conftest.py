from collections.abc import Iterator

import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

import app.models  # noqa: F401 -- registers every table on Base.metadata
from app.db.session import Base


class IntegrationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    test_database_url: str


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(IntegrationSettings().test_database_url)

    # drop_all below is destructive: refuse anything that is not a test database.
    if not url.database or not url.database.endswith("_test"):
        pytest.exit(f"Refusing to run against '{url.database}': the database name must end with '_test'")

    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """
    Each test runs inside a transaction rolled back at teardown. Repositories
    still call commit(): create_savepoint turns those into savepoint releases,
    so nothing outlives the test.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
