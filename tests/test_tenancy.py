"""Cross-tenant / workspace isolation tests (ADAMN tenancy)."""
import uuid

import pytest
import pytest_asyncio
from app.identity.models import User
from app.identity.service import hash_password

from tests.conftest import auth_headers


@pytest_asyncio.fixture
async def user_b(db_session):
    u = User(id=uuid.uuid4(), username="tenant_b", name="Tenant B", role="engineer",
             password_hash=hash_password("TenantBPass123!"), avatar_color="bg-slate-500")
    db_session.add(u)
    await db_session.commit()
    return u


@pytest_asyncio.fixture
async def user_c(db_session):
    u = User(id=uuid.uuid4(), username="tenant_c", name="Tenant C", role="engineer",
             password_hash=hash_password("TenantCPass123!"), avatar_color="bg-slate-500")
    db_session.add(u)
    await db_session.commit()
    return u


@pytest.mark.asyncio
async def test_workspace_crud_and_membership(client, test_user, user_b):
    h = auth_headers(test_user)
    r = await client.get("/api/v1/workspaces", headers=h)
    assert r.status_code == 200 and len(r.json()) >= 1  # default auto-created
    default_ws = r.json()[0]["id"]
    # add B
    r = await client.post(f"/api/v1/workspaces/{default_ws}/members", headers=h,
                          json={"user_id": str(user_b.id), "role": "member"})
    assert r.status_code == 201, r.text
    # B sees the workspace; C-style outsider B2 not member of new ws cannot add members
    rb = await client.get("/api/v1/workspaces", headers=auth_headers(user_b))
    assert any(w["id"] == default_ws for w in rb.json())
    r = await client.post(f"/api/v1/workspaces/{default_ws}/members", headers=auth_headers(user_b),
                          json={"user_id": str(user_b.id), "role": "member"})
    assert r.status_code == 403  # only owner/admin manages membership


@pytest.mark.asyncio
async def test_asset_workspace_sharing_and_code_uniqueness(client, test_user, user_b, user_c):
    ha, hb, hc = auth_headers(test_user), auth_headers(user_b), auth_headers(user_c)
    ws = (await client.get("/api/v1/workspaces", headers=ha)).json()[0]
    await client.post(f"/api/v1/workspaces/{ws['id']}/members", headers=ha,
                      json={"user_id": str(user_b.id), "role": "member"})

    # same asset_code allowed for different owners (per-owner uniqueness)
    ra = await client.post("/api/v1/assets", headers=ha, json={
        "asset_code": "COMP-001", "name": "A compressor", "workspace_id": ws["id"]})
    assert ra.status_code == 201, ra.text
    rb = await client.post("/api/v1/assets", headers=hb, json={
        "asset_code": "COMP-001", "name": "B compressor"})
    assert rb.status_code == 201, rb.text
    # duplicate for same owner still rejected
    rdup = await client.post("/api/v1/assets", headers=ha, json={
        "asset_code": "COMP-001", "name": "dup"})
    assert rdup.status_code == 409

    shared_id = ra.json()["id"]
    # B (member) can read A's shared asset via risk endpoint
    r = await client.get(f"/api/v1/assets/{shared_id}/risk", headers=hb)
    assert r.status_code == 200, r.text
    # C (non-member) gets 404 (existence not leaked)
    r = await client.get(f"/api/v1/assets/{shared_id}/risk", headers=hc)
    assert r.status_code == 404
    r = await client.get("/api/v1/assets", headers=hc)
    assert all(a["id"] != shared_id for a in r.json())
    # C cannot create into A's workspace
    r = await client.post("/api/v1/assets", headers=hc, json={
        "asset_code": "X-1", "name": "intruder", "workspace_id": ws["id"]})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_investigation_cross_tenant_denied(client, test_user, user_c):
    ha, hc = auth_headers(test_user), auth_headers(user_c)
    r = await client.post("/api/v1/investigations", headers=ha, json={
        "asset_code": "TG-1", "symptom": "leak", "analysis": "secret analysis"})
    assert r.status_code == 201
    inv_id = r.json()["id"]
    assert (await client.get(f"/api/v1/investigations/{inv_id}", headers=hc)).status_code == 404
    assert (await client.get(f"/api/v1/investigations/{inv_id}/export.md", headers=hc)).status_code == 404
    listed = (await client.get("/api/v1/investigations", headers=hc)).json()
    assert all(i["id"] != inv_id for i in listed)
