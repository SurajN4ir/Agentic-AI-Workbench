"""Investigation persistence + Markdown report export endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.investigations.models import Investigation

router = APIRouter(prefix="/investigations", tags=["Incident Investigation"])


class InvestigationCreate(BaseModel):
    asset_code: str = Field(..., min_length=1, max_length=64)
    symptom: str = Field(..., min_length=1, max_length=4000)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    analysis: str = ""
    citations_verified: bool | None = None
    model_used: str | None = None
    session_id: str | None = None


class InvestigationReview(BaseModel):
    status: str = Field(pattern="^(open|reviewed|closed)$")
    reviewer_note: str | None = Field(default=None, max_length=2000)


class InvestigationOut(BaseModel):
    id: str
    asset_code: str
    symptom: str
    evidence: list[dict[str, Any]]
    analysis: str
    citations_verified: bool | None
    model_used: str | None
    session_id: str | None
    status: str
    reviewer_username: str | None
    reviewer_note: str | None
    created_at: datetime
    updated_at: datetime


def _out(i: Investigation) -> InvestigationOut:
    return InvestigationOut(
        id=str(i.id), asset_code=i.asset_code, symptom=i.symptom,
        evidence=i.evidence or [], analysis=i.analysis,
        citations_verified=i.citations_verified, model_used=i.model_used,
        session_id=i.session_id, status=i.status,
        reviewer_username=i.reviewer_username, reviewer_note=i.reviewer_note,
        created_at=i.created_at, updated_at=i.updated_at)


def _visible(user: User) -> Any:
    return None if user.role == "admin" else Investigation.user_id == user.id


async def _get_owned(db: AsyncSession, inv_id: str, user: User) -> Investigation:
    try:
        uid = uuid.UUID(inv_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid investigation ID") from exc
    inv = (await db.execute(select(Investigation).where(Investigation.id == uid))).scalar_one_or_none()
    if inv is None or (user.role != "admin" and inv.user_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Investigation not found")
    return inv


@router.post("", response_model=InvestigationOut, status_code=status.HTTP_201_CREATED)
async def create_investigation(payload: InvestigationCreate,
                               user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> InvestigationOut:
    inv = Investigation(user_id=user.id, **payload.model_dump())
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return _out(inv)


@router.get("", response_model=list[InvestigationOut])
async def list_investigations(user: User = Depends(get_current_user),
                              db: AsyncSession = Depends(get_db)) -> list[InvestigationOut]:
    stmt = select(Investigation).order_by(desc(Investigation.created_at)).limit(100)
    vis = _visible(user)
    if vis is not None:
        stmt = stmt.where(vis)
    rows = (await db.execute(stmt)).scalars().all()
    return [_out(r) for r in rows]


@router.get("/{inv_id}", response_model=InvestigationOut)
async def get_investigation(inv_id: str, user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> InvestigationOut:
    return _out(await _get_owned(db, inv_id, user))


@router.patch("/{inv_id}", response_model=InvestigationOut)
async def review_investigation(inv_id: str, payload: InvestigationReview,
                               user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> InvestigationOut:
    inv = await _get_owned(db, inv_id, user)
    inv.status = payload.status
    inv.reviewer_username = user.username
    inv.reviewer_note = payload.reviewer_note
    await db.commit()
    await db.refresh(inv)
    return _out(inv)


@router.get("/{inv_id}/export.md", summary="Export investigation as a Markdown report")
async def export_markdown(inv_id: str, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)) -> Response:
    inv = await _get_owned(db, inv_id, user)
    lines = [
        f"# ADAMN Incident Investigation — {inv.asset_code}", "",
        f"- Generated: {inv.created_at.isoformat()}",
        f"- Status: {inv.status}" + (f" (reviewer: {inv.reviewer_username})" if inv.reviewer_username else ""),
        f"- Model: {inv.model_used or 'n/a'}",
        f"- Citations verified: {inv.citations_verified if inv.citations_verified is not None else 'not checked'}",
        "", "> Advisory analysis only. Hypotheses are not a confirmed engineering diagnosis; human review required.", "",
        "## Observed symptom", "", inv.symptom, "",
        "## Evidence examined", "",
    ]
    if inv.evidence:
        for hit in inv.evidence:
            src = hit.get("filename", "unknown")
            page = hit.get("page_number")
            lines.append(f"- **{src}**" + (f" p.{page}" if page else "") + f": {str(hit.get('content', ''))[:600]}")
    else:
        lines.append("- No evidence chunks were retrieved for this investigation.")
    lines += ["", "## Analysis (agent synthesis)", "", inv.analysis or "(none recorded)", ""]
    if inv.reviewer_note:
        lines += ["## Reviewer note", "", inv.reviewer_note, ""]
    md = "\n".join(lines)
    return Response(content=md, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="investigation_{inv.asset_code}.md"'})
