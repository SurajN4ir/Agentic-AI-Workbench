"""
alembic/env.py — Alembic migration environment.
Reads database URL from environment via app.config (no hardcoded credentials).
"""
from logging.config import fileConfig
import logging

import app.approvals.models  # noqa: F401
import app.artifacts.models  # noqa: F401
import app.assets.models  # noqa: F401
import app.audit.models  # noqa: F401 — registers AuditEvent
import app.identity.models  # noqa: F401 — registers User, Session
import app.investigations.models  # noqa: F401
import app.knowledge.jobs  # noqa: F401
import app.knowledge.models  # noqa: F401
import app.sessions.models  # noqa: F401
import app.tenancy.models  # noqa: F401

# Load our models so Alembic can detect schema changes
from app.database import Base
from sqlalchemy import engine_from_config, pool

from alembic import context

config = context.config

if config.config_file_name is not None:
    try:
        fileConfig(config.config_file_name)
    except Exception:
        # alembic.ini may lack [loggers]/[formatters] sections; migrations must still run.
        logging.basicConfig(level=logging.INFO)

target_metadata = Base.metadata


def get_url() -> str:
    """Build the sync DSN from environment variables. Fails fast if missing."""
    from app.config import get_settings
    s = get_settings()
    return s.database_url_sync


def run_migrations_offline() -> None:
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    cfg = config.get_section(config.config_ini_section) or {}
    cfg["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
