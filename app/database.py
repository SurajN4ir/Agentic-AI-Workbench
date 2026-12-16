"""
app/database.py — Sovereign Workbench Database Layer
=====================================================
SQLAlchemy async engine and session factory.
Supports both production PostgreSQL (+ pgvector) and local persistent SQLite fallback.
Provides both async (API) and sync (Alembic/scripts) access.
"""

import logging
import socket
import sys
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

logger = logging.getLogger("sovereign.database")
settings = get_settings()

# psycopg requires selector sockets on Windows. SQLite has no such requirement
# and the default proactor loop supports Security Lab subprocesses.
if sys.platform == "win32" and settings.database_backend == "postgres":
    import asyncio

    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

SQLITE_FALLBACK_URL = "sqlite+aiosqlite:///workspace/sovereign_workbench.db"


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    pass


def is_postgres_available(host: str, port: int, timeout: float = 0.5) -> bool:
    """Fast probe checking if PostgreSQL port is accepting TCP connections."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _create_engine_for_url(db_url: str) -> AsyncEngine:
    if db_url.startswith("sqlite"):
        return create_async_engine(
            db_url,
            echo=settings.debug,
        )
    return create_async_engine(
        db_url,
        echo=settings.debug,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=3600,
        connect_args={
            "connect_timeout": 5,
            "options": "-c statement_timeout=30000",
        },
    )


# ─── Deliberate Database Backend Selection ────────────────────────────────────
_active_db_url = settings.database_url
if settings.database_backend == "postgres":
    if not is_postgres_available(settings.postgres_host, settings.postgres_port):
        raise RuntimeError(
            f"Configured database backend is 'postgres', but PostgreSQL is not reachable at "
            f"{settings.postgres_host}:{settings.postgres_port}. "
            "To prevent silent data divergence, the application refuses to start. "
            "Either start PostgreSQL or explicitly set DATABASE_BACKEND=sqlite in your environment."
        )
    logger.info("Connecting to production PostgreSQL database at %s:%d", settings.postgres_host, settings.postgres_port)
else:
    Path(settings.sqlite_db_path).parent.mkdir(parents=True, exist_ok=True)
    logger.info("Using deliberate local persistent SQLite database at %s", settings.sqlite_db_path)

# ─── SQLAlchemy Async Engine ──────────────────────────────────────────────────
engine: AsyncEngine = _create_engine_for_url(_active_db_url)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ─── Dependency: async DB session ────────────────────────────────────────────
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency providing a database session per request.
    Rolls back on exception, always closes the session.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ─── Schema initialization ───────────────────────────────────────────────────
async def init_db() -> None:
    """
    Ensures database schema tables exist in the active database engine.
    Auto-table creation is restricted to development/testing environments
    or SQLite backend. In production with PostgreSQL, migrations (Alembic)
    must be run explicitly.
    """
    if settings.app_env == "production" and settings.database_backend == "postgres":
        logger.info("Production PostgreSQL mode: skipping auto-creation of tables (use Alembic migrations).")
        return

    # Ensure models are imported so Base.metadata is fully populated
    import app.approvals.models  # noqa: F401
    import app.artifacts.models  # noqa: F401
    import app.assets.models  # noqa: F401
    import app.audit.models  # noqa: F401
    import app.benchmarks.models  # noqa: F401
    import app.identity.models  # noqa: F401
    import app.investigations.models  # noqa: F401
    import app.knowledge.jobs  # noqa: F401
    import app.knowledge.models  # noqa: F401
    import app.sessions.models  # noqa: F401
    import app.tenancy.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Schema evolution: dynamically add missing columns on SQLite
        if "sqlite" in engine.url.drivername:
            res = await conn.execute(text("PRAGMA table_info(knowledge_documents)"))
            existing_cols = {row[1] for row in res.fetchall()}
            if existing_cols:
                if "status" not in existing_cols:
                    await conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN status VARCHAR(32) DEFAULT 'indexed'"))
                if "error_message" not in existing_cols:
                    await conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN error_message TEXT"))
                if "source_path" not in existing_cols:
                    await conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN source_path VARCHAR(512)"))
                if "updated_at" not in existing_cols:
                    await conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN updated_at DATETIME DEFAULT '2026-01-01 00:00:00'"))
                if "workspace_id" not in existing_cols:
                    await conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN workspace_id CHAR(32)"))
            # Generic workspace_id safety patch for tables predating tenancy
            # (non-Alembic local DBs). Alembic 0003 is the canonical path.
            for _tbl in ("industrial_assets", "investigations", "vision_inspections"):
                _res = await conn.execute(text(f"PRAGMA table_info({_tbl})"))
                _cols = {row[1] for row in _res.fetchall()}
                if _cols and "workspace_id" not in _cols:
                    await conn.execute(text(f"ALTER TABLE {_tbl} ADD COLUMN workspace_id CHAR(32)"))
            _ws_res = await conn.execute(text("PRAGMA table_info(workbench_sessions)"))
            _ws_cols = {row[1] for row in _ws_res.fetchall()}
            if _ws_cols and "chart_state_json" not in _ws_cols:
                await conn.execute(text("ALTER TABLE workbench_sessions ADD COLUMN chart_state_json JSON"))

    logger.info("Database schema initialized on %s", engine.url.render_as_string(hide_password=True))


# ─── Health check ─────────────────────────────────────────────────────────────
async def check_database_health() -> bool:
    """Returns True if the database is reachable and responsive."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.error("Database health check failed on %s: %s", engine.url.render_as_string(hide_password=True), exc)
        return False
