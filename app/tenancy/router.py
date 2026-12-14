"""Workspace CRUD + membership endpoints."""
from __future__ import annotations

import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.tenancy.models import Workspace, WorkspaceMembership
from app.tenancy.service import ensure_default_workspace, my_workspace_ids

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    organization_id: uuid.UUID | None = None


class MemberAdd(BaseModel):
    user_id: uuid.UUID
    role: str = Field(default="member", pattern="^(member|viewer)$")


class WorkspaceOut(BaseModel):
    id: str
    name: str
    slug: str
    owner_user_id: str
    my_role: str
    created_at: datetime


@router.get("", response_model=list[WorkspaceOut], summary="My workspaces (auto-creates a default workspace)")
async def list_workspaces(user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)) -> list[WorkspaceOut]:
    await ensure_default_workspace(db, user)
    ids = await my_workspace_ids(db, user)
    rows = (await db.execute(select(Workspace).where(Workspace.id.in_(ids)))).scalars().all() if ids else []
    out: list[WorkspaceOut] = []
    for ws in rows:
        if ws.owner_user_id == user.id:
            role = "owner"
        else:
            m = (await db.execute(select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == ws.id, WorkspaceMembership.user_id == user.id))).scalar_one_or_none()
            role = m.role if m else "member"
        out.append(WorkspaceOut(id=str(ws.id), name=ws.name, slug=ws.slug,
                                owner_user_id=str(ws.owner_user_id), my_role=role, created_at=ws.created_at))
    return out


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(payload: WorkspaceCreate, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)) -> WorkspaceOut:
    base = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-") or "workspace"
    slug, n = base, 2
    while (await db.execute(select(Workspace).where(Workspace.slug == slug))).scalar_one_or_none():
        slug = f"{base}-{n}"
        n += 1
    ws = Workspace(name=payload.name, slug=slug, owner_user_id=user.id, organization_id=payload.organization_id)
    db.add(ws)
    await db.flush()
    db.add(WorkspaceMembership(workspace_id=ws.id, user_id=user.id, role="owner"))
    await db.commit()
    await db.refresh(ws)
    return WorkspaceOut(id=str(ws.id), name=ws.name, slug=ws.slug, owner_user_id=str(ws.owner_user_id),
                        my_role="owner", created_at=ws.created_at)


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
async def add_member(workspace_id: str, payload: MemberAdd, user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    try:
        wid = uuid.UUID(workspace_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid workspace ID") from exc
    ws = (await db.execute(select(Workspace).where(Workspace.id == wid))).scalar_one_or_none()
    if ws is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    if user.role != "admin" and ws.owner_user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the workspace owner can add members")
    target = (await db.execute(select(User).where(User.id == payload.user_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    existing = (await db.execute(select(WorkspaceMembership).where(
        WorkspaceMembership.workspace_id == wid, WorkspaceMembership.user_id == payload.user_id))).scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already a member")
    db.add(WorkspaceMembership(workspace_id=wid, user_id=payload.user_id, role=payload.role))
    await db.commit()
    return {"workspace_id": str(wid), "user_id": str(payload.user_id), "role": payload.role}
