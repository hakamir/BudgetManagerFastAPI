from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context
from app.config import settings
from app.db.session import Base

# Importer le PACKAGE et non un module précis : `app/models/__init__.py`
# enregistre l'ensemble des modèles dans le registre SQLAlchemy. Cibler un seul
# module (`from app.models import user`) fonctionnait par effet de bord — Python
# exécute l'`__init__.py` du package au passage — mais laissait croire que
# l'autogénération ne dépendait que d'un fichier. Un jour où l'`__init__` aurait
# cessé de tout importer, `--autogenerate` aurait produit une migration
# silencieusement incomplète.
import app.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override sqlalchemy.url with our settings
config.set_main_option("sqlalchemy.url", str(settings.database_url))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()