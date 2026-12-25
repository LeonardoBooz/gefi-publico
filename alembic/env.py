"""Ambiente do Alembic.

A URL vem de src.config (ou seja, do .env), e não de alembic.ini — assim
aplicação e migração nunca apontam para bancos diferentes.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from src.config import DATABASE_URL
from src.orm import models  # noqa: F401  (registra os models no metadata)
from src.orm.engine import Base

config = context.config
config.set_main_option("sqlalchemy.url", DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    conexao_config = config.get_section(config.config_ini_section, {})
    engine = engine_from_config(
        conexao_config, prefix="sqlalchemy.", poolclass=pool.NullPool
    )

    with engine.connect() as conexao:
        context.configure(
            connection=conexao,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
