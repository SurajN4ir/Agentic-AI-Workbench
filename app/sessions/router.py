"""
app/sessions/router.py
======================
Authenticated REST endpoints for listing, resuming, and deleting persistent sessions.
"""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.sessions.models import WorkbenchSession
from app.sessions.service import delete_session, ensure_session, get_session_with_messages, list_sessions

router = APIRouter(prefix="/sessions", tags=["Persistent Sessions"])


class SessionSummaryOut(BaseModel):
    id: str
    user_id: str
    title: str
    chart_state: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class SessionMessageOut(BaseModel):
    id: str
    role: str
    content: str
    model_used: str | None = None
    duration_ms: float | None = None
    route_decision: dict[str, Any] | None = None
    tool_results: list[dict[str, Any]] | None = None
    citations: list[dict[str, Any]] | None = None
    citations_verified: bool | None = None
    artifacts: list[dict[str, Any]] | None = None
    created_at: datetime


class SessionDetailOut(BaseModel):
    session: SessionSummaryOut
    messages: list[SessionMessageOut]


@router.get("", response_model=list[SessionSummaryOut])
async def list_user_sessions(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SessionSummaryOut]:
    rows = await list_sessions(
        db=db,
        user_id=current_user.id,
        is_admin=False,
        limit=limit,
    )
    return [
        SessionSummaryOut(
            id=r.id,
            user_id=str(r.user_id),
            title=r.title,
            chart_state=r.chart_state_json,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.get("/{session_id}", response_model=SessionDetailOut)
async def get_user_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionDetailOut:
    try:
        res = await get_session_with_messages(
            db=db,
            session_id=session_id,
            user_id=current_user.id,
            is_admin=False,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    sess, msgs = res
    return SessionDetailOut(
        session=SessionSummaryOut(
            id=sess.id,
            user_id=str(sess.user_id),
            title=sess.title,
            chart_state=sess.chart_state_json,
            created_at=sess.created_at,
            updated_at=sess.updated_at,
        ),
        messages=[
            SessionMessageOut(
                id=str(m.id),
                role=m.role,
                content=m.content,
                model_used=m.model_used,
                duration_ms=m.duration_ms,
                route_decision=m.route_decision_json,
                tool_results=m.tool_results_json,
                citations=m.citations_json,
                citations_verified=m.citations_verified,
                artifacts=m.artifacts_json,
                created_at=m.created_at,
            )
            for m in msgs
        ],
    )


class RenameSession(BaseModel):
    title: str = Field(min_length=1, max_length=200)


@router.patch("/{session_id}")
async def rename_session(
    session_id: str,
    body: RenameSession,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    session = await db.get(WorkbenchSession, session_id)
    if session is None:
        raise HTTPException(404, "Session not found")
    if session.user_id != current_user.id:
        raise HTTPException(403, "Only the owner can rename a conversation")
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "Enter a title")
    session.title = title
    await db.commit()
    return {"title": title}


class ChartStatePayload(BaseModel):
    document_id: str | None = None
    filename: str | None = Field(default=None, max_length=255)
    view: dict[str, Any] | None = None


@router.patch("/{session_id}/chart-state")
async def update_session_chart_state(
    session_id: str,
    body: ChartStatePayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Persists chart settings and an authorized source document reference for the session."""
    try:
        sess = await ensure_session(
            db=db,
            session_id=session_id,
            user_id=current_user.id,
            is_admin=False,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    if body.document_id is None and body.view is None:
        sess.chart_state_json = None
        await db.commit()
        return {"chart_state": None}

    if body.document_id:
        from app.knowledge.models import KnowledgeDocument

        try:
            doc_uuid = uuid.UUID(body.document_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid document_id") from exc
        doc = await db.get(KnowledgeDocument, doc_uuid)
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced document not found")
        if current_user.role != "admin" and (doc.user_id is None or doc.user_id != current_user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permission denied: referenced document belongs to another user.",
            )

    state_payload: dict[str, Any] = {
        "document_id": body.document_id,
        "filename": body.filename,
        "view": body.view,
    }
    sess.chart_state_json = state_payload
    await db.commit()
    return {"chart_state": state_payload}


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    try:
        deleted = await delete_session(
            db=db,
            session_id=session_id,
            user_id=current_user.id,
            is_admin=False,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
