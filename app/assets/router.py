"""
app/assets/router.py
====================
CRUD & predictive health scoring endpoints for Industrial Assets.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import Table, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assets.models import AssetTelemetry, IndustrialAsset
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
    workspace_id: str | None = None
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
            tables=[cast(Table, IndustrialAsset.__table__), cast(Table, AssetTelemetry.__table__)],
            checkfirst=True,
        )
    )


async def _visible(db: AsyncSession, user: User) -> Any:
    """Tenant-aware visibility: own assets or assets in my workspaces (admin: all)."""
    from app.tenancy.service import my_workspace_ids, visible_filter

    return visible_filter(user, IndustrialAsset.user_id, IndustrialAsset.workspace_id,
                          await my_workspace_ids(db, user))


async def _get_owned(db: AsyncSession, asset_id: str, user: User) -> IndustrialAsset:
    from app.tenancy.service import can_access

    try:
        uid = uuid.UUID(asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid asset ID") from exc
    asset = (await db.execute(select(IndustrialAsset).where(IndustrialAsset.id == uid))).scalar_one_or_none()
    if asset is None or not await can_access(db, user, asset.user_id, asset.workspace_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return asset


@router.get("", response_model=list[AssetOut])
async def list_assets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssetOut]:
    await _ensure_assets_table(db)
    stmt = select(IndustrialAsset).order_by(desc(IndustrialAsset.updated_at))
    vis = await _visible(db, current_user)
    if vis is not None:
        stmt = stmt.where(vis)
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_out(r) for r in rows]


@router.post("", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
async def create_asset(
    payload: AssetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssetOut:
    await _ensure_assets_table(db)
    workspace_id: uuid.UUID | None = None
    if payload.workspace_id:
        from app.tenancy.service import assert_workspace_access

        try:
            ws = await assert_workspace_access(db, current_user, payload.workspace_id)
            workspace_id = ws.id
        except LookupError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    # Unique per owner (not globally): two tenants may both own COMPRESSOR-003.
    existing = (
        await db.execute(select(IndustrialAsset).where(
            IndustrialAsset.asset_code == payload.asset_code.strip(),
            IndustrialAsset.user_id == current_user.id))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Asset '{payload.asset_code}' already exists for your account.",
        )

    score, health_status = compute_asset_health(
        payload.temperature_c, payload.vibration_mms, payload.pressure_psi
    )
    asset = IndustrialAsset(
        user_id=current_user.id,
        workspace_id=workspace_id,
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssetOut:
    await _ensure_assets_table(db)
    asset = await _get_owned(db, asset_id, current_user)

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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await _ensure_assets_table(db)
    asset = await _get_owned(db, asset_id, current_user)
    await db.delete(asset)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Telemetry history & predictive risk ─────────────────────────────────────

class TelemetryIn(BaseModel):
    temperature_c: float | None = None
    vibration_mms: float | None = None
    pressure_psi: float | None = None
    recorded_at: datetime | None = None


class TelemetryOut(BaseModel):
    id: str
    temperature_c: float | None
    vibration_mms: float | None
    pressure_psi: float | None
    source: str
    recorded_at: datetime


def _trend(values: list[float]) -> dict[str, Any]:
    """Least-squares slope per reading + simple stats. Deterministic, no ML claims."""
    if len(values) < 2:
        return {"slope_per_reading": None, "mean": values[0] if values else None, "anomaly_count_z_gt_3": 0}
    n = len(values)
    mean = sum(values) / n
    xs = list(range(n))
    x_mean = sum(xs) / n
    denom = sum((x - x_mean) ** 2 for x in xs) or 1.0
    slope = sum((x - x_mean) * (v - mean) for x, v in zip(xs, values, strict=False)) / denom
    var = sum((v - mean) ** 2 for v in values) / n
    std = var ** 0.5
    anomalies = sum(1 for v in values if std > 0 and abs(v - mean) / std > 3)
    return {"slope_per_reading": round(slope, 4), "mean": round(mean, 3), "anomaly_count_z_gt_3": anomalies}


@router.post("/{asset_id}/telemetry", response_model=TelemetryOut, status_code=status.HTTP_201_CREATED)
async def add_telemetry(asset_id: str, payload: TelemetryIn,
                        current_user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)) -> TelemetryOut:
    await _ensure_assets_table(db)
    asset = await _get_owned(db, asset_id, current_user)
    row = AssetTelemetry(asset_id=asset.id, temperature_c=payload.temperature_c,
                         vibration_mms=payload.vibration_mms, pressure_psi=payload.pressure_psi,
                         source="manual", recorded_at=payload.recorded_at or datetime.now(UTC))
    db.add(row)
    if payload.temperature_c is not None:
        asset.temperature_c = payload.temperature_c
    if payload.vibration_mms is not None:
        asset.vibration_mms = payload.vibration_mms
    if payload.pressure_psi is not None:
        asset.pressure_psi = payload.pressure_psi
    score, health_status = compute_asset_health(asset.temperature_c, asset.vibration_mms, asset.pressure_psi)
    asset.health_score, asset.status = score, health_status
    await db.commit()
    await db.refresh(row)
    return TelemetryOut(id=str(row.id), temperature_c=row.temperature_c, vibration_mms=row.vibration_mms,
                        pressure_psi=row.pressure_psi, source=row.source, recorded_at=row.recorded_at)


@router.get("/{asset_id}/telemetry", response_model=list[TelemetryOut])
async def list_telemetry(asset_id: str, limit: int = 200,
                         current_user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)) -> list[TelemetryOut]:
    await _ensure_assets_table(db)
    asset = await _get_owned(db, asset_id, current_user)
    rows = (await db.execute(
        select(AssetTelemetry).where(AssetTelemetry.asset_id == asset.id)
        .order_by(AssetTelemetry.recorded_at).limit(min(limit, 1000)))).scalars().all()
    return [TelemetryOut(id=str(r.id), temperature_c=r.temperature_c, vibration_mms=r.vibration_mms,
                         pressure_psi=r.pressure_psi, source=r.source, recorded_at=r.recorded_at) for r in rows]


@router.get("/{asset_id}/risk")
async def asset_risk(asset_id: str, current_user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Threshold + trend risk indicators computed from stored readings.
    Rule-based (documented thresholds in compute_asset_health), not a trained ML model."""
    await _ensure_assets_table(db)
    asset = await _get_owned(db, asset_id, current_user)
    rows = (await db.execute(
        select(AssetTelemetry).where(AssetTelemetry.asset_id == asset.id)
        .order_by(AssetTelemetry.recorded_at))).scalars().all()
    score, health_status = compute_asset_health(asset.temperature_c, asset.vibration_mms, asset.pressure_psi)
    def series(attr: str) -> list[float]:
        return [float(getattr(r, attr)) for r in rows if getattr(r, attr) is not None]
    trends = {"temperature_c": _trend(series("temperature_c")),
              "vibration_mms": _trend(series("vibration_mms")),
              "pressure_psi": _trend(series("pressure_psi"))}
    recommendations: list[str] = []
    if asset.temperature_c is not None and asset.temperature_c >= 95:
        recommendations.append("Temperature at/above 95°C rule threshold — schedule inspection; verify against asset manual limits.")
    if asset.vibration_mms is not None and asset.vibration_mms >= 7:
        recommendations.append("Vibration at/above 7 mm/s rule threshold — check alignment/bearing condition per manual.")
    if trends["temperature_c"]["slope_per_reading"] and trends["temperature_c"]["slope_per_reading"] > 0.5:
        recommendations.append("Temperature rising trend over recorded history — monitor closely.")
    if trends["vibration_mms"]["slope_per_reading"] and trends["vibration_mms"]["slope_per_reading"] > 0.2:
        recommendations.append("Vibration rising trend over recorded history — monitor closely.")
    if not recommendations:
        recommendations.append("No rule threshold exceeded on latest reading; continue routine monitoring.")
    return {
        "asset_code": asset.asset_code, "health_score": score, "status": health_status,
        "readings_count": len(rows),
        "data_sources": sorted({r.source for r in rows}) or ["latest_asset_fields_only"],
        "latest": {"temperature_c": asset.temperature_c, "vibration_mms": asset.vibration_mms, "pressure_psi": asset.pressure_psi},
        "thresholds_applied": {"temperature_c_high": 95.0, "temperature_c_warning": 80.0, "vibration_high_mms": 7.0, "vibration_warning_mms": 4.5, "pressure_high_psi": 220.0},
        "trends": trends,
        "recommendations_for_human_review": recommendations,
        "basis": "Deterministic rule thresholds + least-squares trend over stored readings. Not a trained/validated ML model.",
    }


@router.post("/seed-demo", summary="Seed clearly-labeled synthetic demo assets + telemetry (idempotent per user)")
async def seed_demo_assets(current_user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _ensure_assets_table(db)
    import math as _math

    from app.tenancy.service import ensure_default_workspace

    default_ws = await ensure_default_workspace(db, current_user)
    demo = [
        ("MACHINE-001", "Gas Turbine Generator Unit-1", "Gas Turbine", "Sector 4", 94.5, 8.2, 210.0, 0.55, 0.10),
        ("TURBINE-002", "High-Pressure Boiler Feed Pump", "Feed Pump", "Sector 1", 72.1, 2.4, 180.0, 0.02, 0.005),
        ("COMPRESSOR-003", "Air Intake Centrifugal Compressor", "Compressor", "Outdoor Bay", 98.2, 11.5, 205.0, 0.70, 0.16),
    ]
    created: list[str] = []
    now = datetime.now(UTC)
    for code, name, atype, loc, t_end, v_end, p_end, t_slope, v_slope in demo:
        existing = (await db.execute(select(IndustrialAsset).where(
            IndustrialAsset.asset_code == code, IndustrialAsset.user_id == current_user.id))).scalar_one_or_none()
        if existing:
            continue
        score, hstatus = compute_asset_health(t_end, v_end, p_end)
        asset = IndustrialAsset(user_id=current_user.id, workspace_id=default_ws.id, asset_code=code, name=name, asset_type=atype,
                                location=loc, status=hstatus, health_score=score, temperature_c=t_end,
                                vibration_mms=v_end, pressure_psi=p_end,
                                notes="SYNTHETIC DEMO DATA — generated for demonstration, not measured telemetry.")
        db.add(asset)
        await db.flush()
        for i in range(48):
            frac = i / 47
            db.add(AssetTelemetry(
                asset_id=asset.id,
                temperature_c=round(t_end - t_slope * 48 * (1 - frac) + 0.8 * _math.sin(i / 3.0), 2),
                vibration_mms=max(0.1, round(v_end - v_slope * 48 * (1 - frac) + 0.3 * _math.sin(i / 2.0), 2)),
                pressure_psi=round(p_end + 4 * _math.sin(i / 5.0), 2),
                source="synthetic_demo", recorded_at=now - timedelta(hours=47 - i)))
        created.append(code)
    await db.commit()
    return {"created": created, "already_present": [d[0] for d in demo if d[0] not in created],
            "label": "synthetic demonstration data (source=synthetic_demo)"}
