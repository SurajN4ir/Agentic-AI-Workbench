"""
app/audit/router.py — Sovereign Workbench Audit Log Explorer API
================================================================
Admin-only read-only endpoint to inspect append-only audit_events records.
"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditEvent
from app.database import get_db
from app.identity.dependencies import require_role
from app.identity.models import User

router = APIRouter(prefix="/audit", tags=["Audit & Governance"])


class AuditEventOut(BaseModel):
    id: str
    user_id: str | None
    event_type: str
    resource_type: str | None
    resource_id: str | None
    outcome: str
    summary: str | None
    created_at: datetime


@router.get(
    "/events",
    response_model=list[AuditEventOut],
    summary="List recent append-only audit events (admin only)",
)
async def list_audit_events(
    limit: int = Query(default=25, ge=1, le=200),
    event_type: str | None = Query(default=None),
    _admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[AuditEventOut]:
    stmt = select(AuditEvent).order_by(desc(AuditEvent.created_at)).limit(limit)
    if event_type:
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.event_type == event_type)
            .order_by(desc(AuditEvent.created_at))
            .limit(limit)
        )
    rows = (await db.execute(stmt)).scalars().all()
    results: list[AuditEventOut] = []
    for row in rows:
        data: dict[str, Any] = {
            "id": str(row.id),
            "user_id": str(row.user_id) if row.user_id else None,
            "event_type": row.event_type,
            "resource_type": row.resource_type,
            "resource_id": row.resource_id,
            "outcome": row.outcome,
            "summary": row.summary,
            "created_at": row.created_at,
        }
        results.append(AuditEventOut(**data))
    return results
