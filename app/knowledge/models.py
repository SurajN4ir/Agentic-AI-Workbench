"""
app/knowledge/models.py
=======================
SQLAlchemy models for Knowledge Base and pgvector Document Chunks.
Cross-dialect compatible: uses PostgreSQL vector(768) and jsonb in production,
falling back gracefully to standard JSON in SQLite test environments.
"""

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

EMBEDDING_DIM = 384  # Matches default local embedding model (all-minilm:l6-v2)


class KnowledgeCollection(Base):
    """Represents a logical grouping of documents within the knowledge base."""

    __tablename__ = "knowledge_collections"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(
        sa.String(64),
        unique=True,
        nullable=False,
        index=True,
    )
    description: Mapped[str] = mapped_column(
        sa.String(255),
        nullable=False,
        default="",
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        nullable=True,
        index=True,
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


class KnowledgeDocument(Base):
    """Represents an ingested source document (PDF, Word, spreadsheet, text)."""

    __tablename__ = "knowledge_documents"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        primary_key=True,
        default=uuid.uuid4,
    )
    collection_id: Mapped[str] = mapped_column(
        sa.String(64),
        nullable=False,
        default="default",
        index=True,
    )
    filename: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    file_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False, index=True)
    total_chunks: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        sa.String(32),
        nullable=False,
        default="indexed",
        server_default="indexed",
    )
    error_message: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    source_path: Mapped[str | None] = mapped_column(sa.String(512), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        nullable=True,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        sa.ForeignKey("workspaces.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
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

    # Relationships
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentChunk.chunk_index",
    )


class DocumentChunk(Base):
    """Represents an individual chunk of a document with its vector embedding."""

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    content: Mapped[str] = mapped_column(sa.Text, nullable=False)
    section_type: Mapped[str] = mapped_column(sa.String(32), nullable=False, default="paragraph")
    page_number: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    metadata_json: Mapped[dict[str, object]] = mapped_column(
        sa.JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict,
    )
    embedding: Mapped[list[float]] = mapped_column(
        sa.JSON().with_variant(Vector(EMBEDDING_DIM), "postgresql"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    # Relationships
    document: Mapped["KnowledgeDocument"] = relationship(
        "KnowledgeDocument",
        back_populates="chunks",
    )


class VisionInspection(Base):
    """Persisted vision-inspection run (image metadata + OCR + VLM findings).
    Ownership-scoped like documents; enables inspection history."""

    __tablename__ = "vision_inspections"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"), nullable=True, index=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True, index=True)
    filename: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    width: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    height: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    prompt: Mapped[str] = mapped_column(sa.Text, nullable=False, default="")
    ocr_text: Mapped[str] = mapped_column(sa.Text, nullable=False, default="")
    ocr_engine: Mapped[str] = mapped_column(sa.String(64), nullable=False, default="")
    vision_model: Mapped[str] = mapped_column(sa.String(128), nullable=False, default="")
    vision_status: Mapped[str] = mapped_column(sa.String(255), nullable=False, default="")
    vision_analysis: Mapped[str] = mapped_column(sa.Text, nullable=False, default="")
    latency_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    verified_by_human: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), index=True)
