"""
app/sessions/service.py
=======================
Service layer for persistent workbench sessions, fail-closed ownership checks,
and saving/replaying chat turns, citations, tool traces, and artifacts.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.sessions.models import WorkbenchMessage, WorkbenchSession


async def ensure_session(
    db: AsyncSession,
    session_id: str,
    user_id: uuid.UUID,
    title: str | None = None,
    is_admin: bool = False,
) -> WorkbenchSession:
    """Gets or creates a persistent session, failing closed if owned by another user."""
    stmt = select(WorkbenchSession).where(WorkbenchSession.id == session_id)
    existing = (await db.execute(stmt)).scalars().first()
    if existing is not None:
        if not is_admin and existing.user_id != user_id:
            raise PermissionError(f"Access denied: session '{session_id}' belongs to another user.")
        existing.updated_at = datetime.now(UTC)
        return existing

    from app.tools.interface import SESSION_ID_PATTERN

    if len(session_id) > 128 or not SESSION_ID_PATTERN.fullmatch(session_id) or session_id.lower() in {"uploads", "models", "qdrant", "artifacts"}:
        raise PermissionError("Invalid workspace identifier")
    # Never claim a directory without an ownership record.
    directory = Path(get_settings().workspace_dir) / session_id
    if directory.exists() or directory.is_symlink():
        raise PermissionError("Workspace already exists without an ownership record")
    clean_title = (title or "New chat").strip()[:200] or "New chat"
    sess = WorkbenchSession(
        id=session_id,
        user_id=user_id,
        title=clean_title,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(sess)
    await db.flush()
    return sess


async def append_exchange(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: uuid.UUID,
    is_admin: bool,
    user_prompt: str,
    assistant_response: str,
    model_used: str | None = None,
    duration_ms: float | None = None,
    route_decision: dict[str, Any] | None = None,
    tool_results: list[dict[str, Any]] | None = None,
    citations: list[dict[str, Any]] | None = None,
    citations_verified: bool | None = None,
    artifacts: list[dict[str, Any]] | None = None,
) -> None:
    """Persists a user + assistant exchange into the session."""
    sess = await ensure_session(
        db=db,
        session_id=session_id,
        user_id=user_id,
        title=user_prompt[:60],
        is_admin=is_admin,
    )
    now = datetime.now(UTC)
    if sess.title == "New chat" and user_prompt.strip():
        sess.title = user_prompt.strip()[:60]
    sess.updated_at = now

    user_msg = WorkbenchMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        role="user",
        content=user_prompt,
        created_at=now,
    )
    asst_msg = WorkbenchMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        role="assistant",
        content=assistant_response,
        model_used=model_used,
        duration_ms=duration_ms,
        route_decision_json=route_decision,
        tool_results_json=tool_results,
        citations_json=citations,
        citations_verified=citations_verified,
        artifacts_json=artifacts,
        created_at=now,
    )
    db.add(user_msg)
    db.add(asst_msg)
    await db.commit()


async def list_sessions(
    db: AsyncSession,
    user_id: uuid.UUID,
    is_admin: bool = False,
    limit: int = 50,
) -> list[WorkbenchSession]:
    """Lists persistent sessions for the current user (or all for admin)."""
    stmt = select(WorkbenchSession)
    if not is_admin:
        stmt = stmt.where(WorkbenchSession.user_id == user_id)
    stmt = stmt.where((WorkbenchSession.title != "Retained files") | WorkbenchSession.messages.any())
    stmt = stmt.order_by(desc(WorkbenchSession.updated_at)).limit(limit)
    return list((await db.execute(stmt)).scalars().all())


async def get_session_with_messages(
    db: AsyncSession,
    session_id: str,
    user_id: uuid.UUID,
    is_admin: bool = False,
) -> tuple[WorkbenchSession, list[WorkbenchMessage]] | None:
    """Fetches a session and its ordered messages, enforcing ownership."""
    stmt = select(WorkbenchSession).where(WorkbenchSession.id == session_id)
    sess = (await db.execute(stmt)).scalars().first()
    if sess is None:
        return None
    if not is_admin and sess.user_id != user_id:
        raise PermissionError(f"Access denied: session '{session_id}' belongs to another user.")

    msg_stmt = (
        select(WorkbenchMessage)
        .where(WorkbenchMessage.session_id == session_id)
        .order_by(WorkbenchMessage.created_at.asc())
    )
    messages = list((await db.execute(msg_stmt)).scalars().all())
    return sess, messages


async def delete_session(
    db: AsyncSession,
    session_id: str,
    user_id: uuid.UUID,
    is_admin: bool = False,
) -> bool:
    """Deletes a persistent session after verifying ownership."""
    stmt = select(WorkbenchSession).where(WorkbenchSession.id == session_id)
    sess = (await db.execute(stmt)).scalars().first()
    if sess is None:
        return False
    if not is_admin and sess.user_id != user_id:
        raise PermissionError(f"Access denied: session '{session_id}' belongs to another user.")
    if (Path(get_settings().workspace_dir) / session_id).exists():
        # Keep the owner binding for retained files, even after history is cleared.
        from sqlalchemy import delete

        await db.execute(delete(WorkbenchMessage).where(WorkbenchMessage.session_id == session_id))
        sess.title = "Retained files"
    else:
        await db.delete(sess)
    await db.commit()
    return True
