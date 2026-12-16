"""Model operations: status (installed + loaded + GPU), load, unload (admin)."""
from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.identity.dependencies import get_current_user, require_role
from app.identity.models import User
from app.models.lifecycle import get_model_lifecycle_manager
from app.models.registry import get_model_registry

router = APIRouter(prefix="/models", tags=["Model Manager"])
logger = logging.getLogger("sovereign.models.router")


class ModelAction(BaseModel):
    model: str = Field(..., min_length=1, max_length=200)


@router.get("/status")
async def model_status(_user: User = Depends(get_current_user)) -> dict[str, Any]:
    settings = get_settings()
    installed: list[str] = []
    online = False
    try:
        async with httpx.AsyncClient(timeout=3.0) as c:
            r = await c.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                online = True
                installed = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception as exc:
        logger.debug("Ollama status probe failed: %s", exc)
    mgr = get_model_lifecycle_manager()
    gpu = await mgr.get_gpu_memory()
    loaded = await mgr.list_loaded_models(settings.ollama_base_url)
    return {
        "ollama_online": online,
        "installed_models": installed,
        "role_assignments": get_model_registry(),
        "loaded_models": [{"name": m.name, "size_bytes": m.size_bytes,
                           "size_vram_bytes": m.size_vram_bytes, "expires_at": m.expires_at} for m in loaded],
        "active_inference": mgr.active_models(),
        "gpu": {"total_mb": gpu.total_mb, "used_mb": gpu.used_mb, "free_mb": gpu.free_mb, "source": gpu.source},
        "vram_budget_mb": settings.ollama_vram_budget_mb,
        "single_heavy_model": settings.ollama_single_heavy_model,
    }


@router.post("/unload", summary="Unload an idle Ollama model (admin; refuses while inference active)")
async def unload_model(payload: ModelAction,
                       _admin: User = Depends(require_role("admin"))) -> dict[str, Any]:
    mgr = get_model_lifecycle_manager()
    ok = await mgr.unload_model(payload.model, get_settings().ollama_base_url)
    if not ok:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Model not unloaded (unknown, unreachable, or inference still active).")
    return {"unloaded": payload.model}


@router.post("/load", summary="Warm-load a model into Ollama (admin)")
async def load_model(payload: ModelAction,
                     _admin: User = Depends(require_role("admin"))) -> dict[str, Any]:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=180.0) as c:
            r = await c.post(f"{settings.ollama_base_url.rstrip('/')}/api/generate",
                             json={"model": payload.model, "prompt": "", "keep_alive": "30m",
                                   "options": {"num_predict": 1}})
            if r.status_code != 200:
                raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Ollama refused load (HTTP {r.status_code}).")
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Ollama unreachable: {exc}") from exc
    return {"loaded": payload.model}
