from __future__ import annotations

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Investigation(Base):
    """A persisted incident investigation: symptom, evidence retrieved,
    agent analysis text (verbatim from a real agent run), citations,
    and human reviewer status. Hypotheses in `analysis` are advisory,
    never a confirmed diagnosis."""

    __tablename__ = "investigations"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True, index=True)
    asset_code: Mapped[str] = mapped_column(sa.String(64), nullable=False, index=True)
    symptom: Mapped[str] = mapped_column(sa.Text, nullable=False)
    evidence: Mapped[list[dict[str, object]]] = mapped_column(sa.JSON(), nullable=False, default=list)
    analysis: Mapped[str] = mapped_column(sa.Text, nullable=False, default="")
    citations_verified: Mapped[bool | None] = mapped_column(sa.Boolean, nullable=True)
    model_used: Mapped[str | None] = mapped_column(sa.String(128), nullable=True)
    session_id: Mapped[str | None] = mapped_column(sa.String(128), nullable=True)
    status: Mapped[str] = mapped_column(sa.String(32), nullable=False, default="open")  # open|reviewed|closed
    reviewer_username: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    reviewer_note: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC))
