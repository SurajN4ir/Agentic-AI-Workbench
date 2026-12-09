"""Investigation DOCX/PDF exports + vision human-verification tests."""
import uuid

import pytest
import pytest_asyncio
from app.identity.models import User
from app.identity.service import hash_password
from app.knowledge.models import VisionInspection

from tests.conftest import auth_headers


@pytest_asyncio.fixture
async def other_user(db_session):
    u = User(id=uuid.uuid4(), username="vision_other", name="Other", role="engineer",
             password_hash=hash_password("OtherPass123!"), avatar_color="bg-slate-500")
    db_session.add(u)
    await db_session.commit()
    return u


@pytest.mark.asyncio
async def test_investigation_docx_pdf_exports(client, test_user):
    h = auth_headers(test_user)
    r = await client.post("/api/v1/investigations", headers=h, json={
        "asset_code": "TG-9", "symptom": "vibration high",
        "evidence": [{"filename": "manual.pdf", "page_number": 7, "content": "limit 4.5 mm/s"}],
        "analysis": "Hypothesis: misalignment (advisory).", "citations_verified": True,
        "model_used": "llama3.2:latest"})
    assert r.status_code == 201, r.text
    inv_id = r.json()["id"]

    docx = await client.get(f"/api/v1/investigations/{inv_id}/export.docx", headers=h)
    assert docx.status_code == 200, docx.text[:300]
    assert docx.content[:2] == b"PK"  # OOXML zip magic

    pdf = await client.get(f"/api/v1/investigations/{inv_id}/export.pdf", headers=h)
    assert pdf.status_code == 200, pdf.text[:300]
    assert pdf.content[:5] == b"%PDF-"


@pytest.mark.asyncio
async def test_vision_human_verification(client, test_user, other_user, db_session):
    row = VisionInspection(user_id=test_user.id, filename="gauge.png", width=10, height=10,
                           ocr_text="12 bar", ocr_engine="tesseract", vision_model="qwen3.5:4b",
                           vision_status="ok", vision_analysis="Gauge reads 12 bar.")
    db_session.add(row)
    await db_session.commit()
    await db_session.refresh(row)

    h = auth_headers(test_user)
    r = await client.patch(f"/api/v1/knowledge/vision-inspections/{row.id}/verify", headers=h, json={"verified": True})
    assert r.status_code == 200 and r.json()["verified_by_human"] is True
    r = await client.patch(f"/api/v1/knowledge/vision-inspections/{row.id}/verify", headers=h, json={"verified": False})
    assert r.json()["verified_by_human"] is False

    # another user cannot verify (404, existence not leaked)
    r = await client.patch(f"/api/v1/knowledge/vision-inspections/{row.id}/verify",
                           headers=auth_headers(other_user), json={"verified": True})
    assert r.status_code == 404
