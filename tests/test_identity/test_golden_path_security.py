"""
tests/test_identity/test_golden_path_security.py
================================================
P0 & P1 Golden Path security, tenant isolation, session persistence, and HITL approval tests:
  1. Cross-tenant Knowledge Hub isolation (User B cannot list/search/get/chunk/update/delete User A's docs/collections; Admin can).
  2. Cross-tenant RAG tool isolation (_execute_rag_search scopes to owner user_id for non-admin).
  3. Fail-closed Session & Artifact isolation (User B gets 403 on User A's session, artifacts, and agent/run with User A's session_id).
  4. Persistent session reload (messages, citations, tool traces, and artifact metadata survive across requests).
  5. Human Approvals RBAC & audit trail (user submits, non-admin cannot decide -> 403, admin approves -> 200 + SHA-256 authorization_digest + audit events, double-decide -> 409).
"""

import uuid

import pytest
import pytest_asyncio
from app.artifacts.generator import ArtifactGenerator
from app.artifacts.models import ReportSpec, TextBlock
from app.audit.models import AuditEvent
from app.identity.models import User
from app.identity.service import hash_password
from app.knowledge.models import DocumentChunk, KnowledgeCollection, KnowledgeDocument
from app.sessions.service import append_exchange, ensure_session
from app.tools.interface import ToolStatus
from app.tools.registry import get_tool_registry
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers


@pytest_asyncio.fixture
async def second_user(db_session: AsyncSession) -> User:
    """A second regular user (tenant B) to verify cross-tenant isolation."""
    user = User(
        id=uuid.uuid4(),
        username="user_b",
        name="Engineer B",
        role="user",
        password_hash=hash_password("PassB123!"),
        avatar_color="bg-emerald-500",
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.mark.asyncio
async def test_knowledge_cross_tenant_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    second_user: User,
    admin_user: User,
):
    """User B cannot see, inspect, search, or modify User A's collection/documents/chunks."""
    coll_name = "turbine_alpha_private"
    coll = KnowledgeCollection(
        id=uuid.uuid4(),
        name=coll_name,
        description="Confidential Turbine Alpha docs",
        user_id=test_user.id,
    )
    doc_id = uuid.uuid4()
    doc = KnowledgeDocument(
        id=doc_id,
        filename="turbine_alpha_spec.txt",
        file_type="txt",
        file_size_bytes=128,
        collection_id=coll_name,
        status="ready",
        file_hash=uuid.uuid4().hex,
        total_chunks=1,
        user_id=test_user.id,
    )
    chunk_id = uuid.uuid4()
    chunk = DocumentChunk(
        id=chunk_id,
        document_id=doc_id,
        chunk_index=0,
        content="Turbine Alpha maximum bearing temperature is 115 C before trip.",
        metadata_json={"source": "turbine_alpha_spec.txt", "page": 1},
        embedding=[0.1] * 384,
    )
    db_session.add_all([coll, doc, chunk])
    await db_session.commit()

    headers_a = auth_headers(test_user)
    headers_b = auth_headers(second_user)
    headers_admin = auth_headers(admin_user)

    # 1. List collections & documents: User A sees it, User B does not, Admin sees it
    colls_a = await client.get("/api/v1/knowledge/collections", headers=headers_a)
    assert colls_a.status_code == 200
    assert any(c["name"] == coll_name for c in colls_a.json())

    colls_b = await client.get("/api/v1/knowledge/collections", headers=headers_b)
    assert colls_b.status_code == 200
    assert not any(c["name"] == coll_name for c in colls_b.json())

    docs_b = await client.get("/api/v1/knowledge/documents", headers=headers_b)
    assert docs_b.status_code == 200
    assert docs_b.json() == []

    docs_admin = await client.get("/api/v1/knowledge/documents", headers=headers_admin)
    assert docs_admin.status_code == 200
    assert len(docs_admin.json()) >= 1

    # 2. Direct document/chunk access: User B gets 403
    assert (await client.get(f"/api/v1/knowledge/documents/{doc_id}", headers=headers_b)).status_code == 403
    assert (await client.get(f"/api/v1/knowledge/documents/{doc_id}/chunks", headers=headers_b)).status_code == 403
    assert (await client.get(f"/api/v1/knowledge/chunks/{chunk_id}", headers=headers_b)).status_code == 403

    # 3. Collection update/delete: User B gets 403
    assert (
        await client.patch(
            f"/api/v1/knowledge/collections/{coll_name}",
            json={"description": "Tampered"},
            headers=headers_b,
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/knowledge/collections/{coll_name}?delete_documents=true",
            headers=headers_b,
        )
    ).status_code == 403

    # 4. RAG tool execution scoped by user_id (lexical fallback works without Ollama)
    registry = get_tool_registry()
    rag_b = await registry.execute_tool(
        "rag_search",
        {"query": "bearing temperature 115"},
        user=second_user,
        session_id="sess_b_iso",
        db=db_session,
    )
    assert rag_b.status == ToolStatus.SUCCESS
    assert rag_b.data["results"] == []

    rag_a = await registry.execute_tool(
        "rag_search",
        {"query": "bearing temperature 115"},
        user=test_user,
        session_id="sess_a_iso",
        db=db_session,
    )
    assert rag_a.status == ToolStatus.SUCCESS
    assert len(rag_a.data["results"]) >= 1


@pytest.mark.asyncio
async def test_session_and_artifact_isolation_and_persistence(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    second_user: User,
    tmp_path,
    monkeypatch,
):
    """Sessions persist across requests and fail closed for other users."""
    sid = f"sess_{uuid.uuid4().hex[:8]}"
    await ensure_session(db_session, session_id=sid, user_id=test_user.id, title="Turbine T-04")
    await append_exchange(
        db_session,
        session_id=sid,
        user_id=test_user.id,
        is_admin=False,
        user_prompt="Analyze bearing 2 temperature spike",
        assistant_response="Bearing 2 exceeded 115 C threshold [1].",
        model_used="qwen3:8b",
        duration_ms=420.5,
        route_decision={"mode": "agent"},
        tool_results=[{"tool": "rag_search", "success": True}],
        citations=[{"source": "turbine_alpha_spec.txt", "page": 1, "excerpt": "115 C"}],
        citations_verified=True,
        artifacts=[{"filename": "turbine_report.docx", "download_url": f"/api/v1/artifacts/{sid}/turbine_report.docx"}],
    )
    await db_session.commit()

    ArtifactGenerator.generate_docx(
        ReportSpec(title="Turbine Report", sections=[TextBlock(body="Verified finding.")], filename="turbine_report.docx"),
        sid,
    )

    headers_a = auth_headers(test_user)
    headers_b = auth_headers(second_user)

    # User A sees and reloads full persisted session
    list_a = await client.get("/api/v1/sessions", headers=headers_a)
    assert list_a.status_code == 200
    assert any(s["id"] == sid for s in list_a.json())

    detail_a = await client.get(f"/api/v1/sessions/{sid}", headers=headers_a)
    assert detail_a.status_code == 200
    msgs = detail_a.json()["messages"]
    assert len(msgs) == 2
    assert msgs[1]["citations_verified"] is True
    assert msgs[1]["artifacts"][0]["filename"] == "turbine_report.docx"

    url = f"/api/v1/sessions/{sid}"
    assert (await client.patch(url, json={"title": "Research"}, headers=headers_a)).status_code == 200
    assert (await client.patch(url, json={"title": "Other"}, headers=headers_b)).status_code == 403
    assert (await client.patch(url, json={"title": " "}, headers=headers_a)).status_code == 422
    assert (await client.get(url, headers=headers_a)).json()["session"]["title"] == "Research"

    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "workspace_dir", str(tmp_path))
    (tmp_path / sid).mkdir()
    (tmp_path / sid / "result.txt").write_text("Synthetic")
    assert (await client.get("/api/v1/artifacts", headers=headers_a)).json()[0]["filename"] == "result.txt"
    assert not (await client.get("/api/v1/artifacts", headers=headers_b)).json()
    for invalid in (sid, "uploads", "../other"):
        res = await client.post("/api/v1/tools/execute", headers=headers_b,
                                json={"name": "math_eval", "session_id": invalid, "input": {"expression": "2+2"}})
        assert res.status_code == 403

    # User B cannot list, read, delete session, download artifacts, or run agent in User A's session
    list_b = await client.get("/api/v1/sessions", headers=headers_b)
    assert list_b.status_code == 200
    assert not any(s["id"] == sid for s in list_b.json())

    assert (await client.get(f"/api/v1/sessions/{sid}", headers=headers_b)).status_code == 403
    assert (await client.delete(f"/api/v1/sessions/{sid}", headers=headers_b)).status_code == 403
    assert (await client.get(f"/api/v1/artifacts/{sid}", headers=headers_b)).status_code == 403
    assert (await client.get(f"/api/v1/artifacts/{sid}/turbine_report.docx", headers=headers_b)).status_code == 403
    assert (
        await client.post(
            "/api/v1/agent/run",
            json={"prompt": "Read my report", "session_id": sid},
            headers=headers_b,
        )
    ).status_code == 403
    assert (await client.delete(url, headers=headers_a)).status_code == 204
    assert not (await client.get(url, headers=headers_a)).json()["messages"]
    assert (await client.get("/api/v1/artifacts", headers=headers_a)).json()[0]["filename"] == "result.txt"


@pytest.mark.asyncio
async def test_human_approvals_rbac_and_audit_trail(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    second_user: User,
    admin_user: User,
):
    """Approval creation, supervisor-only decision, SHA-256 authorization digest, 409 on re-decide, and audit events."""
    sid = f"sess_{uuid.uuid4().hex[:8]}"
    await ensure_session(db_session, session_id=sid, user_id=test_user.id, title="Approval Test")
    await db_session.commit()

    headers_a = auth_headers(test_user)
    headers_b = auth_headers(second_user)
    headers_admin = auth_headers(admin_user)

    # 1. Engineer submits approval request
    create_resp = await client.post(
        "/api/v1/approvals",
        json={
            "session_id": sid,
            "action_type": "publish_engineering_assessment",
            "target_resource": "Turbine Unit T-04",
            "proposed_action": "Publish official bearing-2 thermal excursion assessment and schedule borescope inspection.",
            "evidence_summary": "Bearing 2 hit 118.4 C vs 115 C trip spec.",
            "citations": [{"source": "turbine_alpha_spec.txt", "page": 1}],
            "artifact_filename": "turbine_report.docx",
        },
        headers=headers_a,
    )
    assert create_resp.status_code == 201
    approval = create_resp.json()
    approval_id = approval["id"]
    assert approval["status"] == "pending"
    assert approval["authorization_digest"] is None

    # 2. Non-admin (including another engineer) cannot approve/reject -> 403
    for non_admin_hdrs in (headers_a, headers_b):
        deny_resp = await client.post(
            f"/api/v1/approvals/{approval_id}/decide",
            json={"decision": "approved", "comment": "Self-approve attempt"},
            headers=non_admin_hdrs,
        )
        assert deny_resp.status_code == 403

    # 3. Admin approves -> 200 with 64-char SHA-256 authorization_digest
    approve_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "approved", "comment": "Evidence verified against manual."},
        headers=headers_admin,
    )
    assert approve_resp.status_code == 200
    decided = approve_resp.json()
    assert decided["status"] == "approved"
    assert decided["reviewer_username"] == admin_user.username
    assert isinstance(decided["authorization_digest"], str)
    assert len(decided["authorization_digest"]) == 64

    # 4. Double-decision rejected with 409
    double_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "rejected", "comment": "Change mind"},
        headers=headers_admin,
    )
    assert double_resp.status_code == 409

    # 5. Verify audit trail recorded both requested and approved events
    events = list(
        (
            await db_session.execute(
                select(AuditEvent).where(AuditEvent.event_type.in_(["approval.requested", "approval.approved"]))
            )
        )
        .scalars()
        .all()
    )
    event_types = {e.event_type for e in events}
    assert "approval.requested" in event_types
    assert "approval.approved" in event_types


@pytest.mark.asyncio
async def test_negative_security_boundaries_audit_and_approvals(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    second_user: User,
    admin_user: User,
):
    """Negative security tests: unauthenticated 401, non-admin audit 403, cross-session approval 403, traversal block."""
    sid = f"sess_{uuid.uuid4().hex[:8]}"
    await ensure_session(db_session, session_id=sid, user_id=test_user.id, title="Owned Session")
    await db_session.commit()

    # 1. Unauthenticated requests fail closed (401/403 from HTTPBearer)
    assert (await client.get("/api/v1/approvals")).status_code in (401, 403)
    assert (await client.get("/api/v1/sessions")).status_code in (401, 403)
    assert (await client.get("/api/v1/audit/events")).status_code in (401, 403)

    headers_a = auth_headers(test_user)
    headers_b = auth_headers(second_user)
    headers_admin = auth_headers(admin_user)

    # 2. Non-admin cannot read audit logs (403); admin can (200)
    assert (await client.get("/api/v1/audit/events", headers=headers_a)).status_code == 403
    assert (await client.get("/api/v1/audit/events", headers=headers_admin)).status_code == 200

    # 3. User B cannot attach an approval request to User A's session (403)
    cross_app = await client.post(
        "/api/v1/approvals",
        json={
            "session_id": sid,
            "action_type": "flag_equipment_review",
            "target_resource": "Turbine Unit T-04",
            "proposed_action": "Attempt to hijack another user's session in approval request.",
            "evidence_summary": "Cross-tenant session hijack attempt.",
        },
        headers=headers_b,
    )
    assert cross_app.status_code == 403

    # 4. Path traversal on artifact download is blocked
    trav = await client.get(f"/api/v1/artifacts/{sid}/..%2F..%2Fsovereign_workbench.db", headers=headers_a)
    assert trav.status_code in (400, 403, 404)


@pytest.mark.asyncio
async def test_session_chart_state_persistence_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    second_user: User,
    tmp_path,
):
    """Verifies per-session chart state + authorized document profiling persist and enforce ownership."""
    csv_file = tmp_path / "pump_telemetry.csv"
    csv_file.write_text("timestamp,bearing_temperature_C\n10:00,57.2\n11:00,79.4\n", encoding="utf-8")

    doc_id = uuid.uuid4()
    doc = KnowledgeDocument(
        id=doc_id,
        filename="pump_telemetry.csv",
        file_type="csv",
        file_size_bytes=csv_file.stat().st_size,
        collection_id="default",
        status="indexed",
        source_path=str(csv_file),
        file_hash=uuid.uuid4().hex,
        total_chunks=1,
        user_id=test_user.id,
    )
    db_session.add(doc)
    sid = f"sess_chart_{uuid.uuid4().hex[:8]}"
    await ensure_session(db_session, session_id=sid, user_id=test_user.id, title="Chart Session")
    await db_session.commit()

    headers_a = auth_headers(test_user)
    headers_b = auth_headers(second_user)

    # 1. Owner saves chart state referencing their own CSV document
    chart_payload = {
        "document_id": str(doc_id),
        "filename": "pump_telemetry.csv",
        "view": {"kind": "Bar", "metric": "bearing_temperature_C", "start": 0, "size": 30, "threshold": 90},
    }
    save_resp = await client.patch(f"/api/v1/sessions/{sid}/chart-state", json=chart_payload, headers=headers_a)
    assert save_resp.status_code == 200
    assert save_resp.json()["chart_state"]["view"]["kind"] == "Bar"

    # 2. Reloading session returns saved chart state
    detail_resp = await client.get(f"/api/v1/sessions/{sid}", headers=headers_a)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["session"]["chart_state"]["document_id"] == str(doc_id)

    # 3. Authorized document profiling succeeds for owner, 403 for User B
    prof_a = await client.post(f"/api/v1/analytics/profile-document/{doc_id}", headers=headers_a)
    assert prof_a.status_code == 200
    assert prof_a.json()["filename"] == "pump_telemetry.csv"
    assert prof_a.json()["rows"] == 2

    prof_b = await client.post(f"/api/v1/analytics/profile-document/{doc_id}", headers=headers_b)
    assert prof_b.status_code == 403

    # 4. User B cannot bind User A's document_id to User B's session
    sid_b = f"sess_chart_b_{uuid.uuid4().hex[:8]}"
    cross_bind = await client.patch(
        f"/api/v1/sessions/{sid_b}/chart-state",
        json=chart_payload,
        headers=headers_b,
    )
    assert cross_bind.status_code == 403

