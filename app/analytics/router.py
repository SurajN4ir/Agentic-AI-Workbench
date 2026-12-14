"""Dataset analytics endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.analytics.service import load_table, profile_dataframe
from app.config import get_settings
from app.identity.dependencies import get_current_user
from app.identity.models import User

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
