"""
app/artifacts/router.py
======================
FastAPI endpoints for deliverable generation and secure authenticated artifact downloads.
Strictly checks authorization and blocks directory traversal attempts.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.artifacts.generator import ArtifactGenerator
from app.artifacts.models import ArtifactInfo, GenerateArtifactRequest
from app.artifacts.service import ArtifactService
from app.audit.models import AuditEvent, AuditEventType
from app.audit.service import emit_event
from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.sessions.models import WorkbenchSession
from app.sessions.service import ensure_session

router = APIRouter(prefix="/artifacts", tags=["Deliverables & Artifacts"])


async def _verify_session_ownership(
    session_id: str,
    current_user: User,
    db: AsyncSession,
    *,
    allow_claim: bool = False,
) -> None:
    """Enforces fail-closed multi-tenant workspace containment on session artifacts."""
    if current_user.role == "admin":
        if allow_claim:
            await ensure_session(db, session_id=session_id, user_id=current_user.id, is_admin=True)
        return

    sess_stmt = select(WorkbenchSession.user_id).where(WorkbenchSession.id == session_id).limit(1)
    owner_id = (await db.execute(sess_stmt)).scalar_one_or_none()
    if owner_id is None:
        audit_stmt = select(AuditEvent.user_id).where(AuditEvent.resource_id == session_id).limit(1)
        owner_id = (await db.execute(audit_stmt)).scalar_one_or_none()

    if owner_id is None:
        if allow_claim:
            await ensure_session(db, session_id=session_id, user_id=current_user.id, is_admin=False)
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: Session '{session_id}' has no verified owner.",
        )

    if str(owner_id) != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: Session '{session_id}' belongs to another user.",
        )


@router.get(
    "/{session_id}",
    response_model=list[ArtifactInfo],
    summary="List generated deliverable files for a session",
)
async def list_session_artifacts(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ArtifactInfo]:
    """Lists all deliverables created during agent task runs inside the session workspace."""
    await _verify_session_ownership(session_id, current_user, db)
    try:
        return ArtifactService.list_artifacts(session_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error inspecting artifacts: {exc}",
        ) from exc


@router.get(
    "/{session_id}/{filename:path}",
    summary="Download a generated deliverable file",
    description="Secure file download endpoint enforcing directory traversal prevention.",
)
async def download_artifact(
    session_id: str,
    filename: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Streams the requested file with appropriate content-type and disposition headers."""
    await _verify_session_ownership(session_id, current_user, db)
    try:
        safe_path, mime_type = ArtifactService.get_artifact_file(session_id, filename)
    except FileNotFoundError as fnf:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(fnf),
        ) from fnf
    except (ValueError, PermissionError) as sec_err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: {sec_err}",
        ) from sec_err

    return FileResponse(
        path=str(safe_path),
        media_type=mime_type,
        filename=safe_path.name,
        headers={"Content-Disposition": f'attachment; filename="{safe_path.name}"'},
    )


@router.post(
    "/generate",
    response_model=ArtifactInfo,
    status_code=status.HTTP_201_CREATED,
    summary="Explicitly generate a Word, Excel, or Markdown report",
)
async def generate_artifact(
    request: GenerateArtifactRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ArtifactInfo:
    """Generates a deliverable file from a structured specification."""
    session_id = request.session_id or str(uuid.uuid4())
    fmt = request.format.lower()

    if request.session_id:
        await _verify_session_ownership(request.session_id, current_user, db, allow_claim=True)
    else:
        await ensure_session(db, session_id=session_id, user_id=current_user.id, is_admin=(current_user.role == "admin"))

    try:
        if fmt == "docx":
            if not request.report_spec:
                raise HTTPException(status_code=400, detail="report_spec required for format 'docx'")
            target = ArtifactGenerator.generate_docx(request.report_spec, session_id)

        elif fmt == "xlsx":
            if not request.spreadsheet_spec:
                raise HTTPException(status_code=400, detail="spreadsheet_spec required for format 'xlsx'")
            target = ArtifactGenerator.generate_xlsx(request.spreadsheet_spec, session_id)

        elif fmt == "pptx":
            if not request.presentation_spec:
                raise HTTPException(status_code=400, detail="presentation_spec required for format 'pptx'")
            target = ArtifactGenerator.generate_pptx(request.presentation_spec, session_id)

        elif fmt == "pdf":
            if not request.report_spec:
                raise HTTPException(status_code=400, detail="report_spec required for format 'pdf'")
            target = ArtifactGenerator.generate_pdf(request.report_spec, session_id)

        elif fmt == "markdown":
            if not request.report_spec:
                raise HTTPException(status_code=400, detail="report_spec required for format 'markdown'")
            target = ArtifactGenerator.generate_markdown(request.report_spec, session_id)

        else:
            raise HTTPException(status_code=400, detail=f"Unsupported deliverable format: '{fmt}'")

        await emit_event(
            db=db,
            event_type=AuditEventType.ARTIFACT_CREATED,
            user_id=str(current_user.id),
            resource_type="artifact",
            resource_id=session_id,
            outcome="success",
            summary=f"Created {fmt} deliverable {target.name} for session {session_id}",
            detail={"filename": target.name, "format": fmt, "size_bytes": target.stat().st_size},
        )

        mime = ArtifactService.get_mime_type(target)
        return ArtifactInfo(
            filename=target.name,
            size_bytes=target.stat().st_size,
            mime_type=mime,
            session_id=session_id,
            download_url=f"/api/v1/artifacts/{session_id}/{target.name}",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Deliverable generation error: {exc}",
        ) from exc
