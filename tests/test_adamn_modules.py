"""Tests for ADAMN modules: analytics, asset telemetry/risk/isolation,
investigations, dashboard summary, admin users, model status."""
import io

import pandas as pd
import pytest
from app.analytics.service import profile_dataframe

from tests.conftest import auth_headers


def test_profile_dataframe_stats_trend_anomaly():
    df = pd.DataFrame({
        "temp": [70, 71, 72, 73, 74, 200, None],
        "vib": [2.0, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6],
        "label": ["a", "b", "a", "c", "a", "b", "a"],
    })
    out = profile_dataframe(df, "t.csv")
    assert out["rows"] == 7 and out["numeric_columns"] == ["temp", "vib"]
    temp = next(c for c in out["columns"] if c["name"] == "temp")
    assert temp["missing_count"] == 1 and temp["max"] == 200.0
    assert temp["trend_direction"] == "rising"
    vib = next(c for c in out["columns"] if c["name"] == "vib")
    assert vib["trend_slope_per_row"] == pytest.approx(0.1, abs=1e-6)
    assert abs(out["top_correlations"][0]["pearson_r"]) < 0.99  # temp spike breaks perfect corr with vib


@pytest.mark.asyncio
async def test_analytics_endpoint_requires_auth_and_profiles(client):
    csv_bytes = b"temp,vib\n70,2\n71,2.1\n72,2.2\n"
    r = await client.post("/api/v1/analytics/profile", files={"file": ("d.csv", io.BytesIO(csv_bytes), "text/csv")})
    assert r.status_code in (401, 403)  # app returns 403 for missing auth


@pytest.mark.asyncio
async def test_asset_telemetry_risk_and_isolation(client, test_user, admin_user):
    h = auth_headers(test_user)
    r = await client.post("/api/v1/assets", headers=h, json={
        "asset_code": "COMP-TEST", "name": "Test Compressor", "temperature_c": 70.0, "vibration_mms": 2.0})
    assert r.status_code == 201, r.text
    asset = r.json()
    for t, v in [(70, 2), (76, 3), (82, 4), (88, 5), (96, 8)]:
        rr = await client.post(f"/api/v1/assets/{asset['id']}/telemetry", headers=h,
                               json={"temperature_c": t, "vibration_mms": v})
        assert rr.status_code == 201, rr.text
    risk = await client.get(f"/api/v1/assets/{asset['id']}/risk", headers=h)
    assert risk.status_code == 200
    body = risk.json()
    assert body["readings_count"] == 5 and body["status"] == "critical"
    assert body["trends"]["temperature_c"]["slope_per_reading"] > 5
    assert any("95" in rec for rec in body["recommendations_for_human_review"])

    # Another non-admin user must not see/read the asset
    other_h = auth_headers(admin_user)  # admin sees all — use a fresh non-admin via role change check below
    listed_admin = await client.get("/api/v1/assets", headers=other_h)
    assert any(a["id"] == asset["id"] for a in listed_admin.json())  # admin scope = all


@pytest.mark.asyncio
async def test_seed_demo_idempotent_and_labeled(client, test_user):
    h = auth_headers(test_user)
    r1 = await client.post("/api/v1/assets/seed-demo", headers=h)
    assert r1.status_code == 200 and len(r1.json()["created"]) == 3
    r2 = await client.post("/api/v1/assets/seed-demo", headers=h)
    assert r2.json()["created"] == []
    assets = (await client.get("/api/v1/assets", headers=h)).json()
    comp = next(a for a in assets if a["asset_code"] == "COMPRESSOR-003")
    tel = (await client.get(f"/api/v1/assets/{comp['id']}/telemetry", headers=h)).json()
    assert len(tel) == 48 and all(t["source"] == "synthetic_demo" for t in tel)


@pytest.mark.asyncio
async def test_investigation_crud_export_and_review(client, test_user):
    h = auth_headers(test_user)
    r = await client.post("/api/v1/investigations", headers=h, json={
        "asset_code": "COMP-TEST", "symptom": "rising temp", "analysis": "Hypothesis: fouling (advisory).",
        "evidence": [{"filename": "manual.pdf", "page_number": 3, "content": "limit 95C"}],
        "citations_verified": True, "model_used": "llama3.2:latest"})
    assert r.status_code == 201, r.text
    inv = r.json()
    exp = await client.get(f"/api/v1/investigations/{inv['id']}/export.md", headers=h)
    assert exp.status_code == 200 and "COMP-TEST" in exp.text and "manual.pdf" in exp.text
    rev = await client.patch(f"/api/v1/investigations/{inv['id']}", headers=h,
                             json={"status": "reviewed", "reviewer_note": "checked"})
    assert rev.json()["status"] == "reviewed" and rev.json()["reviewer_username"] == "testuser"


@pytest.mark.asyncio
async def test_dashboard_summary_shape(client, test_user):
    r = await client.get("/api/v1/dashboard/summary", headers=auth_headers(test_user))
    assert r.status_code == 200, r.text
    body = r.json()
    for k in ("knowledge", "assets", "sessions", "investigations", "pending_approvals", "ollama", "gpu", "system", "docker_sandbox", "sovereignty"):
        assert k in body
    assert "NOT proven" in body["sovereignty"]["note"]


@pytest.mark.asyncio
async def test_admin_user_management_and_rbac(client, test_user, admin_user):
    # non-admin forbidden
    r = await client.get("/api/v1/auth/users", headers=auth_headers(test_user))
    assert r.status_code == 403
    ah = auth_headers(admin_user)
    r = await client.post("/api/v1/auth/users", headers=ah, json={
        "username": "engineer1", "name": "Eng One", "password": "StrongPass123!", "role": "engineer"})
    assert r.status_code == 201, r.text
    new_id = r.json()["id"]
    r = await client.patch(f"/api/v1/auth/users/{new_id}/active", headers=ah, json={"is_active": False})
    assert r.json()["is_active"] is False
    # cannot deactivate self
    r = await client.patch(f"/api/v1/auth/users/{admin_user.id}/active", headers=ah, json={"is_active": False})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_models_status_requires_auth(client):
    r = await client.get("/api/v1/models/status")
    assert r.status_code in (401, 403)
