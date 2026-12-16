"""
app/sessions/models.py
======================
SQLAlchemy ORM models for persistent workbench sessions, messages,
tool traces, citation details, and generated artifact references.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class WorkbenchSession(Base):
    """Persistent user-owned investigation / chat session."""

    __tablename__ = "workbench_sessions"

    id: Mapped[str] = mapped_column(sa.String(128), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(sa.String(200), nullable=False, default="New chat")
    chart_state_json: Mapped[dict[str, Any] | None] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    messages: Mapped[list["WorkbenchMessage"]] = relationship(
        "WorkbenchMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="WorkbenchMessage.created_at.asc()",
    )


class WorkbenchMessage(Base):
    """Single user or assistant turn with persisted citations, tool trace, and artifacts."""

    __tablename__ = "workbench_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        primary_key=True,
        default=uuid.uuid4,
    )
    session_id: Mapped[str] = mapped_column(
        sa.String(128),
        sa.ForeignKey("workbench_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    content: Mapped[str] = mapped_column(sa.Text, nullable=False)
    model_used: Mapped[str | None] = mapped_column(sa.String(128), nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    route_decision_json: Mapped[dict[str, Any] | None] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    tool_results_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    citations_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    citations_verified: Mapped[bool | None] = mapped_column(sa.Boolean, nullable=True)
    artifacts_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    session: Mapped["WorkbenchSession"] = relationship(
        "WorkbenchSession",
        back_populates="messages",
    )
