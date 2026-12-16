"""
app/knowledge/router.py
=======================
FastAPI endpoints for knowledge base management, chunk inspection,
collection lifecycle, re-indexing, and RAG retrieval.
Protected endpoints requiring authentication.
"""

import asyncio
import logging
import math
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import AsyncSessionLocal, get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.knowledge.ocr.base import OCRProcessingError
from app.knowledge.service import KnowledgeService, SearchResult, get_knowledge_service

logger = logging.getLogger("sovereign.knowledge.router")

router = APIRouter(prefix="/knowledge", tags=["Knowledge & RAG"])

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".csv",
    ".xlsx",
    ".txt",
    ".md",
    ".json",
    ".py",
    ".sql",
    ".yaml",
    ".yml",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".sh",
    ".css",
    ".html",
    ".htm",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".tiff",
    ".bmp",
    ".webp",
}


# ─── Pydantic Schemas ─────────────────────────────────────────────────────────


class DocumentUploadResponse(BaseModel):
    id: uuid.UUID
    filename: str
    file_type: str
    file_size_bytes: int
    file_hash: str
    total_chunks: int
    collection_id: str


class IngestionJobOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    document_id: uuid.UUID | None
    filename: str
    collection_id: str
    status: str
    progress_pct: int
    stage: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class SearchRequest(BaseModel):
    query: str = Field(..., description="Semantic search query")
    collection_id: str | None = Field(default=None, description="Optional collection to search within")
    top_k: int = Field(default=5, ge=1, le=20, description="Maximum number of chunks to return")
    min_similarity: float = Field(default=0.35, ge=0.0, le=1.0, description="Minimum cosine similarity threshold")


class SearchResultItem(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    content: str
    similarity: float
    section_type: str
    page_number: int | None
    citation: str
    metadata: dict[str, Any]
    dense_similarity: float
    dense_rank: int
    sparse_score: float
    sparse_rank: int
    rrf_score: float


class SearchResponse(BaseModel):
    query: str
    results_count: int
    results: list[SearchResultItem]
    formatted_context: str


class DocumentDetail(BaseModel):
    id: uuid.UUID
    filename: str
    file_type: str
    file_size_bytes: int
    file_hash: str
    total_chunks: int
    collection_id: str
    status: str
    error_message: str | None
    source_path: str | None
    user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class DocumentSummary(BaseModel):
    id: uuid.UUID
    filename: str
    file_type: str
    file_size_bytes: int
    file_hash: str
    total_chunks: int
    collection_id: str


class DocumentReassignRequest(BaseModel):
    collection_id: str = Field(..., min_length=1, max_length=64)


class CollectionSummary(BaseModel):
    id: uuid.UUID | None
    name: str
    description: str
    document_count: int
    chunk_count: int
    total_bytes: int
    user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CollectionCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=64, description="Alphanumeric slug")
    description: str = Field(default="", max_length=255)


class CollectionUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=255)


class ChunkSummary(BaseModel):
    id: uuid.UUID
    chunk_index: int
    section_type: str
    page_number: int | None
    char_count: int
    content_preview: str
    metadata: dict[str, Any]
    embedding_dim: int
    created_at: datetime


class ChunkListResponse(BaseModel):
    document_id: uuid.UUID
    page: int
    page_size: int
    total_chunks: int
    total_pages: int
    items: list[ChunkSummary]


class ChunkDetail(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    section_type: str
    page_number: int | None
    content: str
    metadata: dict[str, Any]
    embedding_dim: int
    created_at: datetime


class ReindexStatusResponse(BaseModel):
    document_id: uuid.UUID
    status: str
    progress_pct: int
    message: str


# ─── Collection Routes ────────────────────────────────────────────────────────


def _ensure_doc_access(doc: Any, current_user: User) -> None:
    """Fail-closed tenant ownership check for knowledge documents."""
    if current_user.role == "admin":
        return
    if doc.user_id is None or doc.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: document belongs to another user or workspace.",
        )


async def _ensure_collection_access(
    db: AsyncSession,
    name: str,
    current_user: User,
) -> None:
    """Fail-closed tenant ownership check for knowledge collections."""
    if current_user.role == "admin" or name.strip() == "default":
        return
    from sqlalchemy import select

    from app.knowledge.models import KnowledgeCollection

    stmt = select(KnowledgeCollection).where(KnowledgeCollection.name == name.strip())
    coll = (await db.execute(stmt)).scalars().first()
    if coll is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection '{name}' not found.",
        )
    if coll.user_id is None or coll.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: collection belongs to another user or workspace.",
        )


@router.get("/collections", response_model=list[CollectionSummary])
async def list_collections(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> list[CollectionSummary]:
    """Lists knowledge collections scoped to the authenticated user (or all for admin)."""
    owner_filter = None if current_user.role == "admin" else current_user.id
    colls = await service.list_collections(db, user_id=owner_filter)
    return [CollectionSummary(**c) for c in colls]


@router.post("/collections", response_model=CollectionSummary, status_code=status.HTTP_201_CREATED)
async def create_collection(
    payload: CollectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> CollectionSummary:
    """Creates a new knowledge collection."""
    try:
        coll = await service.create_collection(
            db=db,
            name=payload.name,
            description=payload.description,
            user_id=current_user.id,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    return CollectionSummary(
        id=coll.id,
        name=coll.name,
        description=coll.description,
        document_count=0,
        chunk_count=0,
        total_bytes=0,
        user_id=coll.user_id,
        created_at=coll.created_at,
        updated_at=coll.updated_at,
    )


@router.patch("/collections/{name}", response_model=CollectionSummary)
async def update_collection(
    name: str,
    payload: CollectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> CollectionSummary:
    """Updates collection name or description, re-pointing documents if renamed."""
    await _ensure_collection_access(db, name, current_user)
    try:
        coll = await service.update_collection(
            db=db,
            name=name,
            new_name=payload.name,
            description=payload.description,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    # Fetch stats
    owner_filter = None if current_user.role == "admin" else current_user.id
    colls = await service.list_collections(db, user_id=owner_filter)
    target_stat = next((c for c in colls if c["name"] == coll.name), None)
    if not target_stat:
        return CollectionSummary(
            id=coll.id,
            name=coll.name,
            description=coll.description,
            document_count=0,
            chunk_count=0,
            total_bytes=0,
            user_id=coll.user_id,
            created_at=coll.created_at,
            updated_at=coll.updated_at,
        )
    return CollectionSummary(**target_stat)


@router.delete("/collections/{name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_collection(
    name: str,
    reassign_to: str | None = Query(default=None),
    delete_documents: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> None:
    """Deletes a collection after safely reassigning or deleting its documents."""
    await _ensure_collection_access(db, name, current_user)
    try:
        await service.delete_collection(
            db=db,
            name=name,
            reassign_to=reassign_to,
            delete_documents=delete_documents,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


# ─── Document Routes ──────────────────────────────────────────────────────────


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    collection_id: str = Form("default"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentUploadResponse:
    """Uploads and ingests a document into the sovereign knowledge base."""
    filename = file.filename or "uploaded_document"
    ext = Path(filename).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed extensions: {sorted(ALLOWED_EXTENSIONS)}",
        )

    settings = get_settings()
    content = await file.read()
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_bytes} bytes.",
        )

    temp_dir = Path(tempfile.gettempdir()) / "sovereign_uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid.uuid4()}_{filename}"

    try:
        temp_path.write_bytes(content)

        try:
            doc = await service.ingest_file(
                db=db,
                file_path=temp_path,
                filename=filename,
                user_id=current_user.id,
                collection_id=collection_id,
            )
        except OCRProcessingError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.failure.model_dump()) from exc

        return DocumentUploadResponse(
            id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type,
            file_size_bytes=doc.file_size_bytes,
            file_hash=doc.file_hash,
            total_chunks=doc.total_chunks,
            collection_id=doc.collection_id,
        )
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except Exception as unlink_err:
                logger.debug("Temporary upload cleanup notice: %s", unlink_err)


@router.get("/documents", response_model=list[DocumentDetail])
async def list_documents(
    collection_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> list[DocumentDetail]:
    """Lists ingested knowledge documents scoped to the authenticated user (or all for admin)."""
    owner_filter = None if current_user.role == "admin" else current_user.id
    docs = await service.list_documents(db=db, collection_id=collection_id, user_id=owner_filter)
    return [
        DocumentDetail(
            id=d.id,
            filename=d.filename,
            file_type=d.file_type,
            file_size_bytes=d.file_size_bytes,
            file_hash=d.file_hash,
            total_chunks=d.total_chunks,
            collection_id=d.collection_id,
            status=d.status,
            error_message=d.error_message,
            source_path=d.source_path,
            user_id=d.user_id,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d in docs
    ]


@router.get("/documents/{doc_id}", response_model=DocumentDetail)
async def get_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentDetail:
    """Retrieves metadata for a specific document."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with ID '{doc_id}' not found.",
        )
    _ensure_doc_access(doc, current_user)
    return DocumentDetail(
        id=doc.id,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        file_hash=doc.file_hash,
        total_chunks=doc.total_chunks,
        collection_id=doc.collection_id,
        status=doc.status,
        error_message=doc.error_message,
        source_path=doc.source_path,
        user_id=doc.user_id,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("/documents/{doc_id}/file")
async def download_document_source(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> FileResponse:
    """Downloads or previews the preserved original file for an authorized document."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Document '{doc_id}' not found.")
    _ensure_doc_access(doc, current_user)
    if not doc.source_path or not Path(doc.source_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original source file not found.")
    return FileResponse(path=doc.source_path, filename=doc.filename)


@router.post("/upload-async", response_model=IngestionJobOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document_async(
    file: UploadFile = File(...),
    collection_id: str = Form("default"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> IngestionJobOut:
    """Queues an asynchronous background multimodal ingestion job."""
    from app.audit.service import emit_event
    from app.knowledge.jobs import IngestionJob, persist_original_upload, schedule_ingestion_job

    filename = file.filename or "uploaded_document"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed extensions: {sorted(ALLOWED_EXTENSIONS)}",
        )

    settings = get_settings()
    content = await file.read()
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_bytes} bytes.",
        )

    job_id = uuid.uuid4()
    stored = persist_original_upload(current_user.id, job_id, filename, content)
    job = IngestionJob(
        id=job_id,
        user_id=current_user.id,
        filename=filename,
        collection_id=collection_id.strip() or "default",
        status="queued",
        progress_pct=5,
        stage="Queued for multimodal ingestion",
        stored_path=str(stored),
    )
    db.add(job)
    await emit_event(
        db=db,
        event_type="knowledge.ingest.queued",
        user_id=str(current_user.id),
        resource_type="ingestion_job",
        resource_id=str(job_id),
        outcome="queued",
        detail={"filename": filename, "collection_id": job.collection_id, "bytes": len(content)},
        summary=f"Queued background ingestion for '{filename}'",
    )
    await db.commit()
    await db.refresh(job)

    schedule_ingestion_job(job.id)
    return IngestionJobOut(
        id=job.id,
        user_id=job.user_id,
        document_id=job.document_id,
        filename=job.filename,
        collection_id=job.collection_id,
        status=job.status,
        progress_pct=job.progress_pct,
        stage=job.stage,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.get("/jobs", response_model=list[IngestionJobOut])
async def list_ingestion_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[IngestionJobOut]:
    """Lists background ingestion jobs scoped to the authenticated user (or all for admin)."""
    from app.knowledge.jobs import IngestionJob

    stmt = select(IngestionJob).order_by(desc(IngestionJob.created_at)).limit(limit)
    if current_user.role != "admin":
        stmt = stmt.where(IngestionJob.user_id == current_user.id)
    rows = list((await db.execute(stmt)).scalars().all())
    return [
        IngestionJobOut(
            id=j.id,
            user_id=j.user_id,
            document_id=j.document_id,
            filename=j.filename,
            collection_id=j.collection_id,
            status=j.status,
            progress_pct=j.progress_pct,
            stage=j.stage,
            error_message=j.error_message,
            created_at=j.created_at,
            updated_at=j.updated_at,
        )
        for j in rows
    ]


@router.get("/jobs/{job_id}", response_model=IngestionJobOut)
async def get_ingestion_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> IngestionJobOut:
    """Retrieves background ingestion job status with fail-closed ownership check."""
    from app.knowledge.jobs import IngestionJob

    job = (await db.execute(select(IngestionJob).where(IngestionJob.id == job_id))).scalars().first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found.")
    if current_user.role != "admin" and job.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    return IngestionJobOut(
        id=job.id,
        user_id=job.user_id,
        document_id=job.document_id,
        filename=job.filename,
        collection_id=job.collection_id,
        status=job.status,
        progress_pct=job.progress_pct,
        stage=job.stage,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("/jobs/{job_id}/retry", response_model=IngestionJobOut)
async def retry_ingestion_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> IngestionJobOut:
    """Retries a failed background ingestion job owned by the authenticated user."""
    from app.knowledge.jobs import IngestionJob, schedule_ingestion_job

    job = (await db.execute(select(IngestionJob).where(IngestionJob.id == job_id))).scalars().first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found.")
    if current_user.role != "admin" and job.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    if job.status != "failed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Job is '{job.status}', only failed jobs can be retried.")
    if not Path(job.stored_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original uploaded file no longer exists.")

    job.status = "queued"
    job.progress_pct = 5
    job.stage = "Re-queued for retry"
    job.error_message = None
    await db.commit()
    await db.refresh(job)

    schedule_ingestion_job(job.id)
    return IngestionJobOut(
        id=job.id,
        user_id=job.user_id,
        document_id=job.document_id,
        filename=job.filename,
        collection_id=job.collection_id,
        status=job.status,
        progress_pct=job.progress_pct,
        stage=job.stage,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.patch("/documents/{doc_id}", response_model=DocumentDetail)
async def reassign_document_collection(
    doc_id: uuid.UUID,
    payload: DocumentReassignRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentDetail:
    """Reassigns a document to a different collection."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if current_user.role != "admin" and doc.user_id and doc.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    try:
        updated_doc = await service.reassign_document(db, doc_id, payload.collection_id)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    return DocumentDetail(
        id=updated_doc.id,
        filename=updated_doc.filename,
        file_type=updated_doc.file_type,
        file_size_bytes=updated_doc.file_size_bytes,
        file_hash=updated_doc.file_hash,
        total_chunks=updated_doc.total_chunks,
        collection_id=updated_doc.collection_id,
        status=updated_doc.status,
        error_message=updated_doc.error_message,
        source_path=updated_doc.source_path,
        user_id=updated_doc.user_id,
        created_at=updated_doc.created_at,
        updated_at=updated_doc.updated_at,
    )


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> None:
    """Deletes an ingested document and its vector chunks."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with ID '{doc_id}' not found.",
        )
    _ensure_doc_access(doc, current_user)
    if current_user.role != "admin" and doc.user_id and doc.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    deleted = await service.delete_document(db=db, doc_id=doc_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with ID '{doc_id}' not found.",
        )


# ─── Chunk Inspection Routes ──────────────────────────────────────────────────


@router.get("/documents/{doc_id}/chunks", response_model=ChunkListResponse)
async def list_document_chunks(
    doc_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    section_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> ChunkListResponse:
    """Inspects layout-aware chunks of a document with pagination and filters."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _ensure_doc_access(doc, current_user)

    chunks, total = await service.list_document_chunks(
        db=db,
        doc_id=doc_id,
        page=page,
        page_size=page_size,
        section_type=section_type,
        search=search,
    )

    items = [
        ChunkSummary(
            id=c.id,
            chunk_index=c.chunk_index,
            section_type=c.section_type,
            page_number=c.page_number,
            char_count=len(c.content),
            content_preview=c.content[:200] + ("..." if len(c.content) > 200 else ""),
            metadata=c.metadata_json or {},
            embedding_dim=len(c.embedding) if c.embedding is not None else 0,
            created_at=c.created_at,
        )
        for c in chunks
    ]

    total_pages = math.ceil(total / page_size) if total > 0 else 1

    return ChunkListResponse(
        document_id=doc_id,
        page=page,
        page_size=page_size,
        total_chunks=total,
        total_pages=total_pages,
        items=items,
    )


@router.get("/chunks/{chunk_id}", response_model=ChunkDetail)
async def get_chunk_detail(
    chunk_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> ChunkDetail:
    """Retrieves full content and provenance metadata for a single chunk."""
    res = await service.get_chunk_detail(db, chunk_id)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chunk not found")

    chunk, doc = res
    _ensure_doc_access(doc, current_user)
    return ChunkDetail(
        id=chunk.id,
        document_id=doc.id,
        filename=doc.filename,
        chunk_index=chunk.chunk_index,
        section_type=chunk.section_type,
        page_number=chunk.page_number,
        content=chunk.content,
        metadata=chunk.metadata_json or {},
        embedding_dim=len(chunk.embedding) if chunk.embedding is not None else 0,
        created_at=chunk.created_at,
    )


# ─── Re-indexing Routes ───────────────────────────────────────────────────────


@router.post("/documents/{doc_id}/reindex", response_model=ReindexStatusResponse)
async def reindex_document(
    doc_id: uuid.UUID,
    sync: bool = Query(default=False, description="Execute synchronously for testing"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> ReindexStatusResponse:
    """Re-parses and re-embeds document chunks with duplicate run prevention."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if current_user.role != "admin" and doc.user_id and doc.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    try:
        await service.trigger_reindex(db, doc_id)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(ve))

    if sync:
        await service.execute_reindex(db, doc_id)
        stat = service.get_reindex_status(doc_id)
        return ReindexStatusResponse(
            document_id=doc_id,
            status=stat.get("status", "completed"),
            progress_pct=stat.get("progress_pct", 100),
            message=stat.get("message", "Re-indexing complete"),
        )

    async def _run_in_background() -> None:
        async with AsyncSessionLocal() as session:
            await service.execute_reindex(session, doc_id)

    asyncio.create_task(_run_in_background())

    return ReindexStatusResponse(
        document_id=doc_id,
        status="in_progress",
        progress_pct=10,
        message=f"Re-indexing initiated for '{doc.filename}'.",
    )


@router.get("/documents/{doc_id}/reindex-status", response_model=ReindexStatusResponse)
async def get_reindex_status(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> ReindexStatusResponse:
    """Queries live re-indexing progress for a document."""
    doc = await service.get_document(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _ensure_doc_access(doc, current_user)

    stat = service.get_reindex_status(doc_id)
    return ReindexStatusResponse(
        document_id=doc_id,
        status=stat.get("status", doc.status),
        progress_pct=stat.get("progress_pct", 100 if doc.status == "indexed" else 0),
        message=stat.get("message", f"Document status: {doc.status}"),
    )


# ─── Search Route ─────────────────────────────────────────────────────────────


@router.post("/search", response_model=SearchResponse)
async def search_knowledge(
    payload: SearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> SearchResponse:
    """Searches the knowledge base using semantic vector retrieval with tenant isolation."""
    owner_filter = None if current_user.role == "admin" else current_user.id
    results: list[SearchResult] = await service.search(
        db=db,
        query=payload.query,
        top_k=payload.top_k,
        collection_id=payload.collection_id,
        min_similarity=payload.min_similarity,
        user_id=owner_filter,
    )

    items = [
        SearchResultItem(
            chunk_id=r.chunk_id,
            document_id=r.document_id,
            filename=r.filename,
            content=r.content,
            similarity=r.similarity,
            section_type=r.section_type,
            page_number=r.page_number,
            citation=r.citation_header(idx),
            metadata=r.metadata,
            dense_similarity=r.dense_similarity,
            dense_rank=r.dense_rank,
            sparse_score=r.sparse_score,
            sparse_rank=r.sparse_rank,
            rrf_score=r.rrf_score,
        )
        for idx, r in enumerate(results, start=1)
    ]

    context = service.format_context_for_prompt(results)

    return SearchResponse(
        query=payload.query,
        results_count=len(items),
        results=items,
        formatted_context=context,
    )


# ─── Vision Inspection Studio Route ──────────────────────────────────────────


IMAGE_INSPECT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}


@router.post("/vision-inspect", response_model=dict[str, Any])
async def vision_inspect_image(
    file: UploadFile = File(...),
    prompt: str = Form("Inspect this industrial equipment image for gauge readings, serial tags, physical wear, or safety anomalies."),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Runs local OCR extraction + local Ollama vision inspection on an uploaded image."""
    import asyncio
    import base64
    import io
    import time

    import httpx
    from PIL import Image

    from app.config import get_settings
    from app.knowledge.ocr.pipeline import get_ocr_pipeline
    from app.models.registry import get_compatible_model_for_role

    filename = file.filename or "inspection_image.png"
    ext = Path(filename).suffix.lower()
    if ext not in IMAGE_INSPECT_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image type '{ext}'. Allowed: {sorted(IMAGE_INSPECT_EXTENSIONS)}",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image exceeds 10 MB limit.")

    try:
        pil_img: Image.Image = Image.open(io.BytesIO(raw_bytes))
        width, height = pil_img.size
        if pil_img.mode not in ("RGB", "L"):
            pil_img = pil_img.convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid image file: {exc}") from exc

    t0 = time.perf_counter()
    ocr_res = await asyncio.to_thread(get_ocr_pipeline().process_image, pil_img)

    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    b64_img = base64.b64encode(buf.getvalue()).decode("utf-8")

    vision_model = get_compatible_model_for_role("vision", requires_vision=True)
    ollama_url = get_settings().ollama_base_url.rstrip("/")

    # VRAM coordination: evict idle heavy models before vision inference.
    try:
        from app.models.lifecycle import get_model_lifecycle_manager

        await get_model_lifecycle_manager().prepare_for_model(vision_model, ollama_url)
    except Exception as exc:
        logger.debug("VRAM prepare_for_model skipped: %s", exc)  # best-effort; inference below reports real failures
    vision_analysis = ""
    vision_status = "ok"

    try:
        payload = {
            "model": vision_model,
            "system": (
                "You are an industrial multimodal inspection assistant. "
                "Describe only what is visibly observable in the image (equipment type, condition, gauge/label readings, visible anomalies). "
                "Do not invent measurements or asset IDs that are not visible."
            ),
            "prompt": prompt.strip() or "Inspect this image and summarize visible condition, readings, and any anomalies.",
            "images": [b64_img],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.1, "num_predict": 512},
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{ollama_url}/api/generate", json=payload)
            resp.raise_for_status()
            vision_analysis = resp.json().get("response", "").strip()
    except Exception as exc:
        vision_status = f"unavailable: {exc}"

    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    result = {
        "filename": filename,
        "width": width,
        "height": height,
        "ocr_text": ocr_res.text,
        "ocr_engine": ocr_res.engine,
        "ocr_confidence": ocr_res.confidence,
        "vision_model": vision_model,
        "vision_status": vision_status,
        "vision_analysis": vision_analysis,
        "latency_ms": latency_ms,
    }
    # Persist to inspection history (owner-scoped). Failure to persist must not hide the result.
    try:
        from app.knowledge.models import VisionInspection

        row = VisionInspection(
            user_id=current_user.id, filename=filename, width=width, height=height,
            prompt=prompt, ocr_text=ocr_res.text or "", ocr_engine=ocr_res.engine or "",
            vision_model=vision_model, vision_status=vision_status,
            vision_analysis=vision_analysis, latency_ms=float(latency_ms))
        db.add(row)
        await db.commit()
        await db.refresh(row)
        result["inspection_id"] = str(row.id)
    except Exception:
        result["inspection_id"] = None
    return result


@router.get("/vision-inspections", summary="List persisted vision inspection history (owner-scoped)")
async def list_vision_inspections(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    from sqlalchemy import desc
    from sqlalchemy import select as _select

    from app.knowledge.models import VisionInspection

    stmt = _select(VisionInspection).order_by(desc(VisionInspection.created_at)).limit(50)
    if current_user.role != "admin":
        from sqlalchemy import or_ as _or

        from app.tenancy.service import my_workspace_ids

        ws_ids = await my_workspace_ids(db, current_user)
        clauses = [VisionInspection.user_id == current_user.id]
        if ws_ids:
            clauses.append(VisionInspection.workspace_id.in_(ws_ids))
        stmt = stmt.where(_or(*clauses))
    rows = (await db.execute(stmt)).scalars().all()
    return [{
        "inspection_id": str(r.id), "filename": r.filename, "width": r.width, "height": r.height,
        "ocr_engine": r.ocr_engine, "vision_model": r.vision_model, "vision_status": r.vision_status,
        "vision_analysis": r.vision_analysis, "ocr_text": r.ocr_text,
        "latency_ms": r.latency_ms, "verified_by_human": r.verified_by_human,
        "created_at": r.created_at.isoformat(),
    } for r in rows]


class VisionVerifyRequest(BaseModel):
    verified: bool


@router.patch("/vision-inspections/{inspection_id}/verify", summary="Human-verify (or un-verify) a vision inspection")
async def verify_vision_inspection(
    inspection_id: str,
    payload: VisionVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Human verification workflow: an engineer confirms VLM/OCR findings were reviewed."""
    from app.knowledge.models import VisionInspection
    from app.tenancy.service import can_access

    try:
        iid = uuid.UUID(inspection_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid inspection ID") from exc
    row = (await db.execute(select(VisionInspection).where(VisionInspection.id == iid))).scalar_one_or_none()
    if row is None or not await can_access(db, current_user, row.user_id, row.workspace_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inspection not found")
    row.verified_by_human = payload.verified
    await db.commit()
    await db.refresh(row)
    return {"inspection_id": str(row.id), "verified_by_human": row.verified_by_human,
            "verified_by": current_user.username}
