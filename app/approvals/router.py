"""
app/approvals/router.py
=======================
REST endpoints for submitting, listing, and deciding Human-in-the-Loop (HITL)
operational approvals with strict RBAC and append-only audit logging.
"""

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.models import ApprovalRequest
from app.audit.service import emit_event
from app.database import get_db
from app.identity.dependencies import get_current_user, require_role
from app.identity.models import User
from app.sessions.models import WorkbenchSession

router = APIRouter(prefix="/approvals", tags=["Human Approvals"])


class ApprovalCreateRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=128)
    action_type: Literal[
        "publish_engineering_assessment",
        "schedule_maintenance_inspection",
        "flag_equipment_review",
    ] = "publish_engineering_assessment"
    target_resource: str = Field(..., min_length=2, max_length=200)
    proposed_action: str = Field(..., min_length=5, max_length=2000)
    evidence_summary: str = Field(..., min_length=5, max_length=4000)
    citations: list[dict[str, Any]] | None = None
    artifact_filename: str | None = Field(default=None, max_length=255)


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=1000)


class ApprovalOut(BaseModel):
    id: str
    session_id: str | None
    requested_by_user_id: str
    requested_by_username: str
    action_type: str
    target_resource: str
    proposed_action: str
    evidence_summary: str
    citations: list[dict[str, Any]] | None
    artifact_filename: str | None
    status: str
    reviewer_username: str | None
    reviewer_comment: str | None
    authorization_digest: str | None
    created_at: datetime
    decided_at: datetime | None


def _to_out(row: ApprovalRequest) -> ApprovalOut:
    return ApprovalOut(
        id=str(row.id),
        session_id=row.session_id,
        requested_by_user_id=str(row.requested_by_user_id),
        requested_by_username=row.requested_by_username,
        action_type=row.action_type,
        target_resource=row.target_resource,
        proposed_action=row.proposed_action,
        evidence_summary=row.evidence_summary,
        citations=row.citations_json,
        artifact_filename=row.artifact_filename,
        status=row.status,
        reviewer_username=row.reviewer_username,
        reviewer_comment=row.reviewer_comment,
        authorization_digest=row.authorization_digest,
        created_at=row.created_at,
        decided_at=row.decided_at,
    )


@router.post("", response_model=ApprovalOut, status_code=status.HTTP_201_CREATED)
async def create_approval_request(
    payload: ApprovalCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApprovalOut:
    """Submits a specific operational action for supervisor approval."""
    if payload.session_id and current_user.role != "admin":
        sess_stmt = select(WorkbenchSession).where(WorkbenchSession.id == payload.session_id)
        sess = (await db.execute(sess_stmt)).scalars().first()
        if sess is not None and sess.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permission denied: cannot submit approval for another user's session.",
            )

    req = ApprovalRequest(
        id=uuid.uuid4(),
        session_id=payload.session_id,
        requested_by_user_id=current_user.id,
        requested_by_username=current_user.username,
        action_type=payload.action_type,
        target_resource=payload.target_resource.strip(),
        proposed_action=payload.proposed_action.strip(),
        evidence_summary=payload.evidence_summary.strip(),
        citations_json=payload.citations,
        artifact_filename=payload.artifact_filename,
        status="pending",
        created_at=datetime.now(UTC),
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)

    await emit_event(
        db=db,
        event_type="approval.requested",
        user_id=str(current_user.id),
        resource_type="approval_request",
        resource_id=str(req.id),
        outcome="pending",
        detail={
            "action_type": req.action_type,
            "target_resource": req.target_resource,
            "session_id": req.session_id,
            "artifact_filename": req.artifact_filename,
        },
        summary=f"Approval requested by '{current_user.username}' for {req.action_type} on '{req.target_resource}'",
    )
    return _to_out(req)


@router.get("", response_model=list[ApprovalOut])
async def list_approval_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApprovalOut]:
    """Lists approval requests (all for admin/supervisor; own requests for engineers)."""
    stmt = select(ApprovalRequest)
    if current_user.role != "admin":
        stmt = stmt.where(ApprovalRequest.requested_by_user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(ApprovalRequest.status == status_filter)
    stmt = stmt.order_by(desc(ApprovalRequest.created_at))
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_out(r) for r in rows]


@router.post("/{approval_id}/decide", response_model=ApprovalOut)
async def decide_approval_request(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    supervisor: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApprovalOut:
    """Supervisor decision endpoint: authorizes or rejects a specific pending action."""
    stmt = select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
    req = (await db.execute(stmt)).scalars().first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if req.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval request already decided with status '{req.status}'.",
        )

    now = datetime.now(UTC)
    req.status = payload.decision
    req.reviewer_user_id = supervisor.id
    req.reviewer_username = supervisor.username
    req.reviewer_comment = payload.comment.strip()
    req.decided_at = now

    if payload.decision == "approved":
        digest_src = f"{req.id}|{req.action_type}|{req.target_resource}|{supervisor.id}|{now.isoformat()}"
        req.authorization_digest = hashlib.sha256(digest_src.encode("utf-8")).hexdigest()

    await db.commit()
    await db.refresh(req)

    await emit_event(
        db=db,
        event_type=f"approval.{payload.decision}",
        user_id=str(supervisor.id),
        resource_type="approval_request",
        resource_id=str(req.id),
        outcome=payload.decision,
        detail={
            "action_type": req.action_type,
            "target_resource": req.target_resource,
            "requested_by": req.requested_by_username,
            "authorization_digest": req.authorization_digest,
            "comment": req.reviewer_comment,
        },
        summary=f"Supervisor '{supervisor.username}' {payload.decision} {req.action_type} on '{req.target_resource}'",
    )
    return _to_out(req)
