"""
app/approvals/models.py
=======================
SQLAlchemy ORM model for Human-in-the-Loop (HITL) operational action approvals.
Keeps AI-generated findings separate from authorized operational actions.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ApprovalRequest(Base):
    """Represents a pending or decided supervisor approval for a specific operational action."""

    __tablename__ = "approval_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        primary_key=True,
        default=uuid.uuid4,
    )
    session_id: Mapped[str | None] = mapped_column(sa.String(128), nullable=True, index=True)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requested_by_username: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    action_type: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    target_resource: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    proposed_action: Mapped[str] = mapped_column(sa.Text, nullable=False)
    evidence_summary: Mapped[str] = mapped_column(sa.Text, nullable=False)
    citations_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    artifact_filename: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    status: Mapped[str] = mapped_column(sa.String(24), nullable=False, default="pending", index=True)
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        nullable=True,
    )
    reviewer_username: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    reviewer_comment: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    authorization_digest: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    decided_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
