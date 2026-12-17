"""Ambiente do Alembic: usa DATABASE_URL das configurações e o metadata dos models."""

from logging.config import fileConfig

import app.models  # noqa: F401  (registra os models)
from alembic import context
from app.db.base import Base
from app.db.session import obter_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Gera SQL sem conectar (alembic upgrade head --sql)."""
    context.configure(
        url=str(obter_engine().url.render_as_string(hide_password=False)),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Aplica as migrations no banco de DATABASE_URL."""
    with obter_engine().connect() as conexao:
        context.configure(connection=conexao, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
