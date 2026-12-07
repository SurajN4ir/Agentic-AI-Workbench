from __future__ import annotations

import app.security_lab.router as security_lab_router
from httpx import AsyncClient

from tests.conftest import auth_headers


async def test_integration_status_is_admin_only(client: AsyncClient, admin_user, test_user) -> None:
    denied = await client.get("/api/v1/integrations/status", headers=auth_headers(test_user))
    assert denied.status_code == 403

    allowed = await client.get("/api/v1/integrations/status", headers=auth_headers(admin_user))
    assert allowed.status_code == 200
    body = allowed.json()
    assert body["network_isolation_verified"] is False
    assert body["runtime_sandbox_verified"] is False
    assert "garak" in body["integrations"]
    assert "docling" in body["integrations"]
    assert "paddleocr" in body["integrations"]
    assert "qdrant" in body["integrations"]


async def test_garak_run_rejects_non_admin(client: AsyncClient, test_user) -> None:
    response = await client.post(
        "/api/v1/security-lab/runs",
        headers=auth_headers(test_user),
        json={"model": "llama3.2:latest", "probes": ["dan.Dan_11_0"]},
    )
    assert response.status_code == 403


async def test_garak_unavailable_returns_clear_error_without_starting_job(
    client: AsyncClient, admin_user, monkeypatch
) -> None:
    monkeypatch.setattr(security_lab_router, "garak_runtime_details", lambda: ("python.exe", None, False))
    response = await client.post(
        "/api/v1/security-lab/runs",
        headers=auth_headers(admin_user),
        json={"model": "llama3.2:latest", "probes": ["dan.Dan_11_0"]},
    )
    assert response.status_code == 503
    assert "no evaluation was started" in response.json()["detail"]


async def test_garak_request_bounds_and_probe_allowlist(client: AsyncClient, admin_user) -> None:
    headers = auth_headers(admin_user)
    too_long = await client.post(
        "/api/v1/security-lab/runs",
        headers=headers,
        json={"model": "llama3.2:latest", "probes": ["dan.Dan_11_0"], "timeout_seconds": 901},
    )
    assert too_long.status_code == 422

    unapproved = await client.post(
        "/api/v1/security-lab/runs",
        headers=headers,
        json={"model": "llama3.2:latest", "probes": ["arbitrary.shell"]},
    )
    assert unapproved.status_code == 422
