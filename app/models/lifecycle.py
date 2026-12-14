"""
app/models/lifecycle.py
=======================
Hardware-aware local model lifecycle management for Ollama + NVIDIA GPU VRAM.
Monitors /api/ps and nvidia-smi, prevents concurrent load/eviction races,
and unloads idle heavy models without interrupting active inference requests.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache

import httpx

from app.config import get_settings

logger = logging.getLogger("sovereign.models.lifecycle")

_EMBED_HINTS = ("minilm", "embed", "nomic-embed", "bge-")


@dataclass
class GpuMemoryInfo:
    total_mb: int
    used_mb: int
    free_mb: int
    source: str = "nvidia-smi"


@dataclass
class LoadedOllamaModel:
    name: str
    size_bytes: int
    size_vram_bytes: int
    expires_at: str | None = None


def is_heavy_model(model_tag: str) -> bool:
    """Returns True for generative/vision LLMs (False for lightweight embedding models)."""
    lowered = model_tag.lower()
    return not any(hint in lowered for hint in _EMBED_HINTS)


class ModelLifecycleManager:
    """Thread/async-safe lifecycle coordinator for local Ollama models."""

    def __init__(self, vram_budget_mb: int | None = None) -> None:
        settings = get_settings()
        self.vram_budget_mb = vram_budget_mb or settings.ollama_vram_budget_mb
        self.single_heavy_model = settings.ollama_single_heavy_model
        self._lock = asyncio.Lock()
        self._active_counts: dict[str, int] = {}
        self._last_used_at: dict[str, float] = {}

    def active_count(self, model_name: str) -> int:
        return self._active_counts.get(model_name, 0)

    def active_models(self) -> dict[str, int]:
        return {k: v for k, v in self._active_counts.items() if v > 0}

    def evict_other_heavy_sync(self, keep_model: str, base_url: str) -> list[str]:
        """Sync (blocking) variant for non-async callers (OCR vision engine):
        evict idle heavy models other than `keep_model` so a vision/OCR request
        on an 8 GB GPU does not fail with HTTP 500 under co-residency.
        Never evicts models with in-flight inference. Returns evicted names."""
        if not self.single_heavy_model or not is_heavy_model(keep_model):
            return []
        evicted: list[str] = []
        try:
            with httpx.Client(base_url=base_url.rstrip("/"), timeout=httpx.Timeout(10.0, connect=2.0)) as client:
                resp = client.get("/api/ps")
                if resp.status_code != 200:
                    return []
                for item in resp.json().get("models", []) or []:
                    name = str(item.get("name", ""))
                    if not name or name == keep_model or not is_heavy_model(name):
                        continue
                    if self._active_counts.get(name, 0) > 0:
                        continue
                    r = client.post("/api/generate", json={"model": name, "keep_alive": 0, "prompt": ""})
                    if r.status_code == 200:
                        evicted.append(name)
        except Exception as exc:  # best-effort coordination; inference proceeds regardless
            logger.debug("Sync VRAM eviction skipped/failed: %s", exc)
        if evicted:
            logger.info("Evicted idle heavy models %s before %s (VRAM coordination)", evicted, keep_model)
        return evicted

    async def get_gpu_memory(self) -> GpuMemoryInfo:
        """Queries local NVIDIA GPU VRAM via nvidia-smi with graceful fallback."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "nvidia-smi",
                "--query-gpu=memory.total,memory.used,memory.free",
                "--format=csv,noheader,nounits",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=3.0)
            if proc.returncode == 0:
                line = stdout.decode("utf-8", errors="replace").strip().splitlines()[0]
                total_s, used_s, free_s = [part.strip() for part in line.split(",")[:3]]
                return GpuMemoryInfo(
                    total_mb=int(float(total_s)),
                    used_mb=int(float(used_s)),
                    free_mb=int(float(free_s)),
                    source="nvidia-smi",
                )
        except Exception as exc:
            logger.debug("GPU VRAM query unavailable (%s); using configured budget %d MB", exc, self.vram_budget_mb)
        return GpuMemoryInfo(
            total_mb=self.vram_budget_mb,
            used_mb=0,
            free_mb=self.vram_budget_mb,
            source="unavailable",
        )

    async def list_loaded_models(
        self,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> list[LoadedOllamaModel]:
        """Inspects Ollama /api/ps to identify currently loaded models and VRAM usage."""
        try:
            async with httpx.AsyncClient(
                base_url=base_url.rstrip("/"),
                timeout=httpx.Timeout(3.0, connect=2.0),
                transport=transport,
            ) as client:
                resp = await client.get("/api/ps")
                if resp.status_code != 200:
                    return []
                data = resp.json()
                models_raw = data.get("models") if isinstance(data, dict) else []
                if not isinstance(models_raw, list):
                    return []
                loaded: list[LoadedOllamaModel] = []
                for item in models_raw:
                    if isinstance(item, dict) and item.get("name"):
                        loaded.append(
                            LoadedOllamaModel(
                                name=str(item["name"]),
                                size_bytes=int(item.get("size") or 0),
                                size_vram_bytes=int(item.get("size_vram") or 0),
                                expires_at=str(item.get("expires_at")) if item.get("expires_at") else None,
                            )
                        )
                return loaded
        except Exception as exc:
            logger.debug("Ollama /api/ps inspection skipped/failed: %s", exc)
            return []

    async def unload_model(
        self,
        model_name: str,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> bool:
        """Unloads an idle model via Ollama keep_alive=0. Never evicts an active model."""
        if self._active_counts.get(model_name, 0) > 0:
            logger.info("Skipping eviction of '%s': active inference in progress.", model_name)
            return False
        try:
            async with httpx.AsyncClient(
                base_url=base_url.rstrip("/"),
                timeout=httpx.Timeout(10.0, connect=2.0),
                transport=transport,
            ) as client:
                resp = await client.post(
                    "/api/generate",
                    json={"model": model_name, "keep_alive": 0, "prompt": ""},
                )
                if resp.status_code == 200:
                    logger.info("Unloaded idle Ollama model '%s' (keep_alive=0).", model_name)
                    return True
        except Exception as exc:
            logger.warning("Failed to unload Ollama model '%s': %s", model_name, exc)
        return False

    async def prepare_for_model(
        self,
        model_name: str,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        estimated_vram_mb: int = 3500,
    ) -> list[str]:
        """Evicts idle heavy models if needed before loading `model_name`."""
        if not is_heavy_model(model_name):
            return []

        evicted: list[str] = []
        loaded = await self.list_loaded_models(base_url, transport=transport)
        if not loaded:
            return []

        already_loaded = any(m.name == model_name for m in loaded)
        if already_loaded:
            return []

        gpu = await self.get_gpu_memory()
        needs_eviction = gpu.free_mb < estimated_vram_mb or self.single_heavy_model
        if not needs_eviction:
            return []

        for m in loaded:
            if m.name == model_name or not is_heavy_model(m.name):
                continue
            if self._active_counts.get(m.name, 0) > 0:
                continue
            if await self.unload_model(m.name, base_url, transport=transport):
                evicted.append(m.name)
        return evicted

    @asynccontextmanager
    async def use_model(
        self,
        model_name: str,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        estimated_vram_mb: int = 3500,
    ) -> AsyncIterator[None]:
        """Serializes load/eviction decisions and tracks active inference refcounts."""
        async with self._lock:
            if transport is None:
                await self.prepare_for_model(
                    model_name=model_name,
                    base_url=base_url,
                    transport=transport,
                    estimated_vram_mb=estimated_vram_mb,
                )
            self._active_counts[model_name] = self._active_counts.get(model_name, 0) + 1

        try:
            yield
        finally:
            async with self._lock:
                cur = self._active_counts.get(model_name, 1)
                self._active_counts[model_name] = max(0, cur - 1)
                self._last_used_at[model_name] = time.monotonic()


@lru_cache(maxsize=1)
def get_model_lifecycle_manager() -> ModelLifecycleManager:
    return ModelLifecycleManager()
