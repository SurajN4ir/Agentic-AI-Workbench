"""Investigation persistence + Markdown report export endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.investigations.models import Investigation

if TYPE_CHECKING:
    from app.artifacts.models import ReportSpec

router = APIRouter(prefix="/investigations", tags=["Incident Investigation"])


class InvestigationCreate(BaseModel):
    asset_code: str = Field(..., min_length=1, max_length=64)
    workspace_id: str | None = None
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


async def _visible(db: AsyncSession, user: User) -> Any:
    from app.tenancy.service import my_workspace_ids, visible_filter

    return visible_filter(user, Investigation.user_id, Investigation.workspace_id,
                          await my_workspace_ids(db, user))


async def _get_owned(db: AsyncSession, inv_id: str, user: User) -> Investigation:
    from app.tenancy.service import can_access

    try:
        uid = uuid.UUID(inv_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid investigation ID") from exc
    inv = (await db.execute(select(Investigation).where(Investigation.id == uid))).scalar_one_or_none()
    if inv is None or not await can_access(db, user, inv.user_id, inv.workspace_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Investigation not found")
    return inv


@router.post("", response_model=InvestigationOut, status_code=status.HTTP_201_CREATED)
async def create_investigation(payload: InvestigationCreate,
                               user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> InvestigationOut:
    data = payload.model_dump()
    if data.get("workspace_id"):
        from app.tenancy.service import assert_workspace_access

        try:
            ws = await assert_workspace_access(db, user, data["workspace_id"])
        except LookupError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found") from exc
        except PermissionError as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        data["workspace_id"] = ws.id
    inv = Investigation(user_id=user.id, **data)
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return _out(inv)


@router.get("", response_model=list[InvestigationOut])
async def list_investigations(user: User = Depends(get_current_user),
                              db: AsyncSession = Depends(get_db)) -> list[InvestigationOut]:
    stmt = select(Investigation).order_by(desc(Investigation.created_at)).limit(100)
    vis = await _visible(db, user)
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


def _report_spec(inv: Investigation, fmt: str) -> ReportSpec:
    from app.artifacts.models import ReportSpec, TextBlock

    evidence_lines = []
    for hit in inv.evidence or []:
        src = hit.get("filename", "unknown")
        page = hit.get("page_number")
        evidence_lines.append(f"[{src}" + (f" | Page {page}]" if page else "]") + f" {str(hit.get('content', ''))[:600]}")
    return ReportSpec(
        title=f"ADAMN Incident Investigation — {inv.asset_code}",
        subtitle=f"Status: {inv.status} · Model: {inv.model_used or 'n/a'} · Citations verified: "
                 f"{inv.citations_verified if inv.citations_verified is not None else 'not checked'}",
        author="ADAMN Workbench",
        filename=f"investigation_{inv.asset_code}.{fmt}",
        sections=[
            TextBlock(heading="Advisory notice", body="Advisory analysis only. Hypotheses are not a confirmed engineering diagnosis; human review is required before action."),
            TextBlock(heading="Observed symptom", body=inv.symptom),
            TextBlock(heading="Evidence examined", body="\n".join(evidence_lines) if evidence_lines else "No evidence chunks were retrieved for this investigation."),
            TextBlock(heading="Analysis (agent synthesis)", body=inv.analysis or "(none recorded)"),
            TextBlock(heading="Review", body=(f"Reviewer: {inv.reviewer_username}\n{inv.reviewer_note}" if inv.reviewer_note else "Not yet reviewed by a human.")),
            TextBlock(heading="Provenance", body=f"Investigation ID: {inv.id}\nGenerated: {inv.created_at.isoformat()}\nSession: {inv.session_id or 'n/a'}"),
        ],
    )


@router.get("/{inv_id}/export.docx", summary="Export investigation as a DOCX report")
async def export_docx(inv_id: str, user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)) -> Response:
    from fastapi.responses import FileResponse

    from app.artifacts.generator import ArtifactGenerator

    inv = await _get_owned(db, inv_id, user)
    path = ArtifactGenerator.generate_docx(_report_spec(inv, "docx"), inv.session_id or f"inv_{inv.id}")
    return FileResponse(path, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=path.name)


@router.get("/{inv_id}/export.pdf", summary="Export investigation as a PDF report")
async def export_pdf(inv_id: str, user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)) -> Response:
    from fastapi.responses import FileResponse

    from app.artifacts.generator import ArtifactGenerator

    inv = await _get_owned(db, inv_id, user)
    path = ArtifactGenerator.generate_pdf(_report_spec(inv, "pdf"), inv.session_id or f"inv_{inv.id}")
    return FileResponse(path, media_type="application/pdf", filename=path.name)
