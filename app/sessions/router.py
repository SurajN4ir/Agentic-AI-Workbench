"""
app/sessions/router.py
======================
Authenticated REST endpoints for listing, resuming, and deleting persistent sessions.
"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.sessions.service import delete_session, get_session_with_messages, list_sessions

router = APIRouter(prefix="/sessions", tags=["Persistent Sessions"])


class SessionSummaryOut(BaseModel):
    id: str
    user_id: str
    title: str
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
        is_admin=(current_user.role == "admin"),
        limit=limit,
    )
    return [
        SessionSummaryOut(
            id=r.id,
            user_id=str(r.user_id),
            title=r.title,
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
            is_admin=(current_user.role == "admin"),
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
            is_admin=(current_user.role == "admin"),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
