"""
app/assets/models.py
====================
SQLAlchemy model for the Industrial Asset Registry & Predictive Maintenance module.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class IndustrialAsset(Base):
    """Registered industrial equipment asset with telemetry readings and health status."""

    __tablename__ = "industrial_assets"
    __table_args__ = (UniqueConstraint("user_id", "asset_code", name="uq_asset_per_owner"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True, index=True)
    asset_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(100), nullable=False, default="Turbine / Pump")
    location: Mapped[str] = mapped_column(String(150), nullable=False, default="Plant Sector 1")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    health_score: Mapped[int] = mapped_column(Integer, nullable=False, default=95)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    vibration_mms: Mapped[float | None] = mapped_column(Float, nullable=True)
    pressure_psi: Mapped[float | None] = mapped_column(Float, nullable=True)
    linked_document: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class AssetTelemetry(Base):
    """One timestamped telemetry reading for an asset. History enables trend /
    anomaly computation for predictive maintenance; `source` distinguishes
    real entered readings from clearly-labeled synthetic demo data."""

    __tablename__ = "asset_telemetry"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("industrial_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    vibration_mms: Mapped[float | None] = mapped_column(Float, nullable=True)
    pressure_psi: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")  # manual|synthetic_demo
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), index=True)
