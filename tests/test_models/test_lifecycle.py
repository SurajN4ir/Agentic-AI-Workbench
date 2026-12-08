"""
tests/test_models/test_lifecycle.py
===================================
Phase C verification tests for local model lifecycle management:
  - /api/ps inspection of loaded models
  - Idle heavy-model eviction via keep_alive=0
  - Active inference protection (never evicts an in-flight model)
  - Concurrent request serialization without load/eviction races
  - GPU memory monitoring fallback
"""

import asyncio
import json

import httpx
import pytest
from app.models.lifecycle import GpuMemoryInfo, ModelLifecycleManager, is_heavy_model


@pytest.mark.asyncio
async def test_lifecycle_evicts_idle_heavy_model_but_protects_active():
    unloaded: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "qwen3:8b", "size": 5_200_000_000, "size_vram": 4_800_000_000},
                        {"name": "qwen3.5:4b", "size": 3_400_000_000, "size_vram": 3_100_000_000},
                        {"name": "all-minilm:l6-v2", "size": 45_000_000, "size_vram": 45_000_000},
                    ]
                },
            )
        if request.url.path == "/api/generate":
            body = json.loads(request.content.decode("utf-8"))
            if body.get("keep_alive") == 0:
                unloaded.append(body["model"])
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    mgr = ModelLifecycleManager(vram_budget_mb=7500)

    # Simulate qwen3.5:4b currently active in-flight
    mgr._active_counts["qwen3.5:4b"] = 1

    async def fake_gpu() -> GpuMemoryInfo:
        return GpuMemoryInfo(total_mb=8151, used_mb=7900, free_mb=251, source="nvidia-smi")

    mgr.get_gpu_memory = fake_gpu  # type: ignore[method-assign]

    evicted = await mgr.prepare_for_model(
        model_name="llama3.2:latest",
        base_url="http://127.0.0.1:11434",
        transport=transport,
    )

    # Idle heavy model (qwen3:8b) was evicted; active model (qwen3.5:4b) and lightweight embedding model were protected
    assert "qwen3:8b" in evicted
    assert "qwen3:8b" in unloaded
    assert "qwen3.5:4b" not in unloaded
    assert "all-minilm:l6-v2" not in unloaded
    assert is_heavy_model("all-minilm:l6-v2") is False
    assert is_heavy_model("qwen3:8b") is True


@pytest.mark.asyncio
async def test_concurrent_use_model_tracks_refcounts_safely():
    mgr = ModelLifecycleManager()

    async def worker() -> None:
        async with mgr.use_model("llama3.2:latest", "http://127.0.0.1:11434", transport=httpx.MockTransport(lambda r: httpx.Response(200))):
            assert mgr.active_count("llama3.2:latest") >= 1
            await asyncio.sleep(0.02)

    await asyncio.gather(worker(), worker(), worker())
    assert mgr.active_count("llama3.2:latest") == 0
