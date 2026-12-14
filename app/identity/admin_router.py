"""Admin user management (User Access & Auth module): list/create/enable-disable users."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditEventType
from app.audit.service import emit_event
from app.database import get_db
from app.identity.dependencies import require_role
from app.identity.models import User
from app.identity.schemas import UserProfile
from app.identity.service import hash_password

router = APIRouter(prefix="/auth", tags=["auth-admin"])


class AdminUserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=12, max_length=256)
    role: str = Field(default="user", pattern="^(admin|engineer|analyst|operator|viewer|user)$")
    email: str | None = Field(default=None, max_length=256)


class AdminUserActive(BaseModel):
    is_active: bool


@router.get("/users", response_model=list[UserProfile])
async def list_users(_admin: Annotated[User, Depends(require_role("admin"))],
                     db: Annotated[AsyncSession, Depends(get_db)]) -> list[User]:
    rows = (await db.execute(select(User).order_by(User.created_at))).scalars().all()
    return list(rows)


@router.post("/users", response_model=UserProfile, status_code=status.HTTP_201_CREATED)
async def create_user(body: AdminUserCreate, request: Request,
                      admin: Annotated[User, Depends(require_role("admin"))],
                      db: Annotated[AsyncSession, Depends(get_db)]) -> User:
    existing = (await db.execute(select(User).where(User.username == body.username))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists.")
    user = User(username=body.username, name=body.name, email=body.email, role=body.role,
                password_hash=hash_password(body.password), is_active=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    await emit_event(db, AuditEventType.USER_CREATED, user_id=str(admin.id),
                     ip_address=request.client.host if request.client else "unknown",
                     summary=f"Admin created user '{user.username}' role={user.role}.")
    return user


@router.patch("/users/{user_id}/active", response_model=UserProfile)
async def set_user_active(user_id: str, body: AdminUserActive, request: Request,
                          admin: Annotated[User, Depends(require_role("admin"))],
                          db: Annotated[AsyncSession, Depends(get_db)]) -> User:
    try:
        uid = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user ID") from exc
    user = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id and not body.is_active:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account.")
    user.is_active = body.is_active
    await db.commit()
    await db.refresh(user)
    await emit_event(db, "USER_UPDATED", user_id=str(admin.id),
                     ip_address=request.client.host if request.client else "unknown",
                     summary=f"Set user '{user.username}' active={body.is_active}.")
    return user
