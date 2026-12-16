"""
app/knowledge/jobs.py
=====================
Background ingestion job tracking, safe original-file preservation,
atomic rollback on failure, and retry support for Knowledge Hub uploads.
"""

import asyncio
import logging
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, Integer, String, Text, Uuid, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.audit.service import emit_event
from app.config import get_settings
from app.database import AsyncSessionLocal, Base
from app.knowledge.ocr.base import OCRProcessingError

logger = logging.getLogger("sovereign.knowledge.jobs")



def safe_upload_filename(filename: str) -> str:
    """Sanitizes an uploaded filename to a single safe path segment."""
    base = Path(filename).name.strip() or "uploaded_file"
    return re.sub(r"[^a-zA-Z0-9._\-]", "_", base)[:180]


def persist_original_upload(user_id: uuid.UUID, job_id: uuid.UUID, filename: str, content: bytes) -> Path:
    """Stores original uploaded bytes inside workspace/uploads/<user_id>/."""
    user_dir = Path(get_settings().workspace_dir) / "uploads" / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    target = user_dir / f"{job_id}_{safe_upload_filename(filename)}"
    target.write_bytes(content)
    return target


class IngestionJob(Base):
    """Persistent background ingestion job state."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    collection_id: Mapped[str] = mapped_column(String(100), default="default", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False, index=True)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stage: Mapped[str] = mapped_column(String(120), default="Queued for multimodal ingestion", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


async def run_ingestion_job(job_id: uuid.UUID) -> None:
    """Executes an ingestion job in the background with progress tracking and atomic rollback."""
    from app.knowledge.service import get_knowledge_service

    service = get_knowledge_service()
    async with AsyncSessionLocal() as db:
        job = (await db.execute(select(IngestionJob).where(IngestionJob.id == job_id))).scalars().first()
        if job is None:
            return

        job.status = "processing"
        job.progress_pct = 20
        job.stage = "Parsing & extracting multimodal content"
        job.error_message = None
        await db.commit()

        file_path = Path(job.stored_path)
        try:
            job.progress_pct = 55
            job.stage = "Generating chunks & local embeddings"
            await db.commit()

            doc = await service.ingest_file(
                db=db,
                file_path=file_path,
                filename=job.filename,
                user_id=job.user_id,
                collection_id=job.collection_id,
                source_path=str(file_path),
            )
            job.document_id = doc.id
            job.status = "completed"
            job.progress_pct = 100
            job.stage = f"Indexed {doc.total_chunks} searchable chunks"
            await emit_event(
                db=db,
                event_type="knowledge.ingest.completed",
                user_id=str(job.user_id),
                resource_type="knowledge_document",
                resource_id=str(doc.id),
                outcome="success",
                detail={"job_id": str(job.id), "filename": job.filename, "chunks": doc.total_chunks},
                summary=f"Background ingestion completed for '{job.filename}' ({doc.total_chunks} chunks)",
            )
            await db.commit()
        except OCRProcessingError as exc:
            await db.rollback()
            await _mark_job_failed(db, job_id, f"{exc.failure.code}: {exc.failure.message}")
        except Exception as exc:
            await db.rollback()
            logger.exception("Background ingestion failed for job %s (%s)", job_id, job.filename)
            await _mark_job_failed(db, job_id, str(exc))


async def _mark_job_failed(db: AsyncSession, job_id: uuid.UUID, error_msg: str) -> None:
    job = (await db.execute(select(IngestionJob).where(IngestionJob.id == job_id))).scalars().first()
    if job is None:
        return
    job.status = "failed"
    job.progress_pct = 0
    job.stage = "Ingestion failed"
    job.error_message = error_msg[:2000]
    job.document_id = None
    await emit_event(
        db=db,
        event_type="knowledge.ingest.failed",
        user_id=str(job.user_id),
        resource_type="ingestion_job",
        resource_id=str(job.id),
        outcome="error",
        detail={"job_id": str(job.id), "filename": job.filename, "error": job.error_message},
        summary=f"Background ingestion failed for '{job.filename}'",
    )
    await db.commit()


_ACTIVE_TASKS: set[asyncio.Task[None]] = set()


def schedule_ingestion_job(job_id: uuid.UUID) -> None:
    """Schedules a background asyncio task and retains a strong reference until completion."""
    task = asyncio.create_task(run_ingestion_job(job_id))
    _ACTIVE_TASKS.add(task)
    task.add_done_callback(_ACTIVE_TASKS.discard)
