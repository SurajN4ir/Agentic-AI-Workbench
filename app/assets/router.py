"""
app/assets/router.py
====================
CRUD & predictive health scoring endpoints for Industrial Assets.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import Table, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assets.models import IndustrialAsset
from app.database import Base, get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User

router = APIRouter(prefix="/assets", tags=["Industrial Assets"])


def compute_asset_health(
    temperature_c: float | None,
    vibration_mms: float | None,
    pressure_psi: float | None,
) -> tuple[int, Literal["normal", "warning", "critical"]]:
    """Deterministic industrial threshold health scorer."""
    score = 100
    if temperature_c is not None:
        if temperature_c >= 95.0:
            score -= 35
        elif temperature_c >= 80.0:
            score -= 15
    if vibration_mms is not None:
        if vibration_mms >= 7.0:
            score -= 40
        elif vibration_mms >= 4.5:
            score -= 20
    if pressure_psi is not None and pressure_psi >= 220.0:
        score -= 20

    score = max(10, min(100, score))
    if score < 60:
        return score, "critical"
    if score < 85:
        return score, "warning"
    return score, "normal"


class AssetCreateRequest(BaseModel):
    asset_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=200)
    asset_type: str = Field(default="Turbine / Pump", max_length=100)
    location: str = Field(default="Plant Sector 1", max_length=150)
    temperature_c: float | None = None
    vibration_mms: float | None = None
    pressure_psi: float | None = None
    linked_document: str | None = Field(default=None, max_length=255)
    notes: str | None = None


class AssetUpdateRequest(BaseModel):
    temperature_c: float | None = None
    vibration_mms: float | None = None
    pressure_psi: float | None = None
    linked_document: str | None = None
    notes: str | None = None


class AssetOut(BaseModel):
    id: str
    asset_code: str
    name: str
    asset_type: str
    location: str
    status: str
    health_score: int
    temperature_c: float | None
    vibration_mms: float | None
    pressure_psi: float | None
    linked_document: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


def _to_out(a: IndustrialAsset) -> AssetOut:
    return AssetOut(
        id=str(a.id),
        asset_code=a.asset_code,
        name=a.name,
        asset_type=a.asset_type,
        location=a.location,
        status=a.status,
        health_score=a.health_score,
        temperature_c=a.temperature_c,
        vibration_mms=a.vibration_mms,
        pressure_psi=a.pressure_psi,
        linked_document=a.linked_document,
        notes=a.notes,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


async def _ensure_assets_table(db: AsyncSession) -> None:
    conn = await db.connection()
    await conn.run_sync(
        lambda sync_conn: Base.metadata.create_all(
            bind=sync_conn,
            tables=[cast(Table, IndustrialAsset.__table__)],
            checkfirst=True,
        )
    )


@router.get("", response_model=list[AssetOut])
async def list_assets(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssetOut]:
    await _ensure_assets_table(db)
    rows = (await db.execute(select(IndustrialAsset).order_by(desc(IndustrialAsset.updated_at)))).scalars().all()
    return [_to_out(r) for r in rows]


@router.post("", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
async def create_asset(
    payload: AssetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssetOut:
    await _ensure_assets_table(db)
    existing = (
        await db.execute(select(IndustrialAsset).where(IndustrialAsset.asset_code == payload.asset_code.strip()))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Asset '{payload.asset_code}' already exists.",
        )

    score, health_status = compute_asset_health(
        payload.temperature_c, payload.vibration_mms, payload.pressure_psi
    )
    asset = IndustrialAsset(
        user_id=current_user.id,
        asset_code=payload.asset_code.strip(),
        name=payload.name.strip(),
        asset_type=payload.asset_type.strip(),
        location=payload.location.strip(),
        status=health_status,
        health_score=score,
        temperature_c=payload.temperature_c,
        vibration_mms=payload.vibration_mms,
        pressure_psi=payload.pressure_psi,
        linked_document=payload.linked_document,
        notes=payload.notes,
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return _to_out(asset)


@router.patch("/{asset_id}", response_model=AssetOut)
async def update_asset(
    asset_id: str,
    payload: AssetUpdateRequest,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssetOut:
    try:
        uid = uuid.UUID(asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid asset ID") from exc

    asset = (await db.execute(select(IndustrialAsset).where(IndustrialAsset.id == uid))).scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    if payload.temperature_c is not None:
        asset.temperature_c = payload.temperature_c
    if payload.vibration_mms is not None:
        asset.vibration_mms = payload.vibration_mms
    if payload.pressure_psi is not None:
        asset.pressure_psi = payload.pressure_psi
    if payload.linked_document is not None:
        asset.linked_document = payload.linked_document
    if payload.notes is not None:
        asset.notes = payload.notes

    score, health_status = compute_asset_health(
        asset.temperature_c, asset.vibration_mms, asset.pressure_psi
    )
    asset.health_score = score
    asset.status = health_status

    await db.commit()
    await db.refresh(asset)
    return _to_out(asset)


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_asset(
    asset_id: str,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        uid = uuid.UUID(asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid asset ID") from exc

    asset = (await db.execute(select(IndustrialAsset).where(IndustrialAsset.id == uid))).scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    await db.delete(asset)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
