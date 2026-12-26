"""Alembic environment configuration."""

from logging.config import fileConfig

from alembic import context
from sqlmodel import SQLModel

from app.database import engine
from app.models import *  # noqa: F401,F403 — import all models so Alembic discovers them

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for Alembic autogeneration (Finding E2)
target_metadata = SQLModel.metadata

def run_migrations_offline():
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=None, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    """Run migrations in 'online' mode."""
    connectable = engine
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
