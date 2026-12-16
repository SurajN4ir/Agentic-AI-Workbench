"""Real aggregate dashboard summary. Every figure comes from the DB,
Ollama, GPU probe, or OS counters — nothing fabricated."""
from __future__ import annotations

import logging
import shutil
import subprocess
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assets.models import IndustrialAsset
from app.audit.models import AuditEvent
from app.config import get_settings
from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.investigations.models import Investigation
from app.knowledge.models import DocumentChunk, KnowledgeCollection, KnowledgeDocument
from app.sessions.models import WorkbenchSession

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
logger = logging.getLogger("sovereign.dashboard")


def _docker_status() -> str:
    if not get_settings().allow_sandbox:
        return "disabled by configuration"
    docker = shutil.which("docker")
    if docker is None:
        return "unavailable (docker CLI not on PATH)"
    try:
        r = subprocess.run([docker, "info", "--format", "{{.ServerVersion}}"],
                           capture_output=True, timeout=3, text=True, check=False)
        return "available" if r.returncode == 0 else "unavailable (daemon not reachable)"
    except Exception:
        return "unknown"


@router.get("/summary", summary="Real operational summary (DB counts, Ollama, GPU, CPU/RAM)")
async def dashboard_summary(user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    admin = user.role == "admin"

    async def count(model: Any, *where: Any) -> int:
        stmt = select(func.count()).select_from(model)
        for w in where:
            stmt = stmt.where(w)
        return int((await db.execute(stmt)).scalar_one())

    chunk_stmt = select(func.count()).select_from(DocumentChunk)
    if not admin:
        chunk_stmt = chunk_stmt.where(DocumentChunk.document_id.in_(
            select(KnowledgeDocument.id).where(KnowledgeDocument.user_id == user.id)))
    total_chunks = int((await db.execute(chunk_stmt)).scalar_one())

    def scope(model: Any) -> tuple[Any, ...]:
        return () if admin else (model.user_id == user.id,)

    assets_scope = () if admin else (IndustrialAsset.user_id == user.id,)
    asset_rows = (await db.execute(
        select(IndustrialAsset.status, func.count()).group_by(IndustrialAsset.status)
        .where(*assets_scope))).all() if assets_scope else \
        (await db.execute(select(IndustrialAsset.status, func.count()).group_by(IndustrialAsset.status))).all()

    from app.approvals.models import ApprovalRequest
    ollama_installed: list[str] = []
    ollama_ok = False
    try:
        import httpx
        async with httpx.AsyncClient(timeout=2.0) as c:
            r = await c.get(f"{get_settings().ollama_base_url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                ollama_ok = True
                ollama_installed = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception as exc:
        logger.debug("Ollama probe failed: %s", exc)

    from app.models.lifecycle import get_model_lifecycle_manager
    mgr = get_model_lifecycle_manager()
    gpu = await mgr.get_gpu_memory()
    loaded = await mgr.list_loaded_models(get_settings().ollama_base_url)

    system: dict[str, Any] = {"cpu_ram": "unavailable"}
    try:
        import psutil
        vm = psutil.virtual_memory()
        system = {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "ram_total_mb": round(vm.total / 1e6), "ram_used_mb": round(vm.used / 1e6),
            "ram_percent": vm.percent, "source": "psutil (this machine)",
        }
    except Exception as exc:
        system = {"cpu_ram": f"unavailable ({exc})"}

    audit_stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(8)
    if not admin:
        audit_stmt = audit_stmt.where(AuditEvent.user_id == user.id)
    audits = (await db.execute(audit_stmt)).scalars().all()

    return {
        "scope": "all (admin)" if admin else "own workspace",
        "knowledge": {
            "documents": await count(KnowledgeDocument, *scope(KnowledgeDocument)),
            "chunks": total_chunks,
            "collections": await count(KnowledgeCollection, *scope(KnowledgeCollection)),
        },
        "assets": {"total": sum(int(c) for _, c in asset_rows),
                   "by_status": {s: int(c) for s, c in asset_rows}},
        "sessions": await count(WorkbenchSession, *(() if admin else (WorkbenchSession.user_id == user.id,))),
        "investigations": await count(Investigation, *scope(Investigation)),
        "pending_approvals": await count(ApprovalRequest, ApprovalRequest.status == "pending",
                                         *(() if admin else (ApprovalRequest.requested_by_user_id == user.id,))),
        "ollama": {"online": ollama_ok, "installed_models": ollama_installed,
                   "loaded_models": [{"name": m.name, "size_vram_bytes": m.size_vram_bytes} for m in loaded],
                   "source": f"{get_settings().ollama_base_url}/api/tags + /api/ps"},
        "gpu": {"total_mb": gpu.total_mb, "used_mb": gpu.used_mb, "free_mb": gpu.free_mb, "source": gpu.source},
        "system": system,
        "docker_sandbox": _docker_status(),
        "recent_audit": [{"event_type": a.event_type, "outcome": a.outcome,
                          "summary": a.summary, "created_at": a.created_at.isoformat()} for a in audits],
        "sovereignty": {
            "ollama_base_url": get_settings().ollama_base_url,
            "strict_offline_flag": get_settings().strict_offline,
            "note": "Local Ollama endpoint configured; host network isolation is NOT proven by this app and must be enforced/verified at OS/deployment level.",
        },
    }
