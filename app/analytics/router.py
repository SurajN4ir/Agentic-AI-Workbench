"""Dataset analytics endpoints."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.service import load_table, profile_dataframe
from app.config import get_settings
from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.knowledge.models import KnowledgeDocument

router = APIRouter(prefix="/analytics", tags=["Data Analysis"])

MAX_ROWS = 200_000


@router.post("/profile", summary="Profile an uploaded CSV/XLSX industrial dataset")
async def profile_dataset(
    file: UploadFile = File(...),
    _user: User = Depends(get_current_user),
) -> dict[str, Any]:
    filename = file.filename or "dataset.csv"
    if not filename.lower().endswith((".csv", ".xlsx", ".xls", ".txt")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload a CSV or XLSX dataset.")
    raw = await file.read()
    if len(raw) > get_settings().max_upload_size_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Dataset exceeds upload size limit.")
    try:
        df = load_table(raw, filename)
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Could not parse dataset: {exc}") from exc
    if df.empty:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Dataset has no rows/columns to profile.")
    truncated = len(df) > MAX_ROWS
    if truncated:
        df = df.head(MAX_ROWS)
    result = profile_dataframe(df, filename)
    result["truncated_to_rows"] = MAX_ROWS if truncated else None
    return result


@router.post("/profile-document/{doc_id}", summary="Profile an authorized Knowledge Hub CSV/XLSX document")
async def profile_knowledge_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Re-profiles a preserved CSV/XLSX document after enforcing tenant ownership."""
    doc = await db.get(KnowledgeDocument, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset document not found.")
    if current_user.role != "admin" and (doc.user_id is None or doc.user_id != current_user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Permission denied: dataset belongs to another user.")
    if not doc.filename.lower().endswith((".csv", ".xlsx", ".xls", ".txt")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Document is not a CSV or XLSX dataset.")
    if not doc.source_path or not Path(doc.source_path).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Original dataset file is no longer available.")

    raw = Path(doc.source_path).read_bytes()
    try:
        df = load_table(raw, doc.filename)
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Could not parse dataset: {exc}") from exc
    if df.empty:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Dataset has no rows/columns to profile.")
    truncated = len(df) > MAX_ROWS
    if truncated:
        df = df.head(MAX_ROWS)
    result = profile_dataframe(df, doc.filename)
    result["truncated_to_rows"] = MAX_ROWS if truncated else None
    result["document_id"] = str(doc.id)
    return result
