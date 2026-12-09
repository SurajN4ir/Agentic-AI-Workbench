"""Tenancy visibility helpers + workspace API."""
from __future__ import annotations

import re
import uuid
from typing import Any

from typing import cast

from sqlalchemy import ColumnElement, Table, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.identity.models import User
from app.tenancy.models import Organization, Workspace, WorkspaceMembership


async def ensure_tenancy_tables(db: AsyncSession) -> None:
    """Create tenancy tables if missing (safe on existing DBs; metadata checkfirst)."""
    conn = await db.connection()
    await conn.run_sync(
        lambda c: Base.metadata.create_all(
            bind=c,
            tables=[cast(Table, Organization.__table__), cast(Table, Workspace.__table__),
                    cast(Table, WorkspaceMembership.__table__)],
            checkfirst=True,
        )
    )


async def my_workspace_ids(db: AsyncSession, user: User) -> list[uuid.UUID]:
    """Workspaces the user owns or is a member of."""
    await ensure_tenancy_tables(db)
    owned = (await db.execute(select(Workspace.id).where(Workspace.owner_user_id == user.id))).scalars().all()
    member = (await db.execute(select(WorkspaceMembership.workspace_id).where(WorkspaceMembership.user_id == user.id))).scalars().all()
    return list(dict.fromkeys([*owned, *member]))


def visible_filter(user: User, owner_col: Any, workspace_col: Any, workspace_ids: list[uuid.UUID]) -> ColumnElement[bool] | None:
    """SQLAlchemy filter for list queries. None = no restriction (admin)."""
    if user.role == "admin":
        return None
    clauses: list[Any] = [owner_col == user.id]
    if workspace_ids:
        clauses.append(workspace_col.in_(workspace_ids))
    return or_(*clauses)


async def can_access(db: AsyncSession, user: User, owner_id: uuid.UUID | None,
                     workspace_id: uuid.UUID | None) -> bool:
    if user.role == "admin":
        return True
    if owner_id is not None and owner_id == user.id:
        return True
    if workspace_id is not None and workspace_id in await my_workspace_ids(db, user):
        return True
    return False


async def ensure_default_workspace(db: AsyncSession, user: User) -> Workspace:
    await ensure_tenancy_tables(db)
    ws = (await db.execute(select(Workspace).where(Workspace.owner_user_id == user.id)
                           .order_by(Workspace.created_at))).scalars().first()
    if ws:
        return ws
    slug = re.sub(r"[^a-z0-9]+", "-", f"{user.username}-default".lower()).strip("-") or "default"
    ws = Workspace(name=f"{user.username} workspace", slug=slug, owner_user_id=user.id)
    db.add(ws)
    await db.commit()
    await db.refresh(ws)
    m = WorkspaceMembership(workspace_id=ws.id, user_id=user.id, role="owner")
    db.add(m)
    await db.commit()
    return ws


async def assert_workspace_access(db: AsyncSession, user: User, workspace_id: uuid.UUID | str) -> Workspace:
    """Raise PermissionError unless user is owner/member (admin bypass)."""
    try:
        wid = workspace_id if isinstance(workspace_id, uuid.UUID) else uuid.UUID(str(workspace_id))
    except ValueError as exc:
        raise PermissionError("Invalid workspace ID") from exc
    ws = (await db.execute(select(Workspace).where(Workspace.id == wid))).scalar_one_or_none()
    if ws is None:
        raise LookupError("Workspace not found")
    if user.role == "admin" or ws.owner_user_id == user.id:
        return ws
    m = (await db.execute(select(WorkspaceMembership).where(
        WorkspaceMembership.workspace_id == wid, WorkspaceMembership.user_id == user.id))).scalar_one_or_none()
    if m is None:
        raise PermissionError("Not a member of this workspace")
    return ws
