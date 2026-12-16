"""Run with python -m scripts.submission_check after building the frontend."""

import argparse
import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright


async def seed():
    from app.database import AsyncSessionLocal, engine, init_db
    from app.identity.models import User
    from app.identity.service import hash_password

    await init_db()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                username="reviewer",
                name="Synthetic reviewer",
                role="admin",
                password_hash=hash_password(password),
                must_change_password=False,
            )
        )
        if not postgres:
            from app.knowledge.jobs import IngestionJob
            from sqlalchemy import select

            await db.flush()
            owner = await db.scalar(select(User.id))
            db.add(IngestionJob(user_id=owner, filename="interrupted.txt",
                                stored_path=str(out / "interrupted.txt"), status="processing"))
        await db.commit()
    await engine.dispose()


def review(page):
    page.set_default_timeout(12000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda r: errors.append(f"{r.status} {r.url.split('?')[0]}") if r.status >= 400 else None)
    page.goto(url)
    page.locator("#login-username").fill("reviewer")
    page.locator("[type=password]").fill(password)
    page.get_by_role("button", name="Sign In").click()
    page.get_by_label("Chat", exact=True).wait_for()
    main = page.locator("main")
    page.screenshot(path=str(out / "home.png"))
    page.keyboard.press("Control+k")
    finder = page.get_by_label("Find tools and recent chats")
    finder.fill("Knowledge Hub")
    finder.press("Enter")
    main.get_by_role("heading", name="Knowledge Hub", exact=True).wait_for()
    assert not finder.input_value()
    for width in (1024, 390):
        page.set_viewport_size({"width": width, "height": 800})
        assert main.locator(".hub").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        page.screenshot(path=str(out / f"knowledge-{width}.png"))
    page.set_viewport_size({"width": 1440, "height": 900})

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    def visit(label):
        for section, children in {
            "Administration": ("Governance", "Model Manager", "Security and integrations"),
            "Workflows & Tasks": ("Incident Investigation", "Approvals", "Pipeline Inspector", "Asset Registry"),
            "Data & Files": ("Tools and Math", "Data and Telemetry", "Vision Inspection"),
            "Security & Audit": ("Observability", "Evaluations"),
        }.items():
            if label in children:
                page.get_by_label(section, exact=True).click()
        page.get_by_label(label, exact=True).click()
        page.wait_for_timeout(850)
        if label == "Operations Center":
            main.get_by_text("GPU:", exact=False).first.wait_for()
        elif label == "Model Manager":
            button("Refresh Ollama Models").click()
            main.get_by_text("llama3.2:latest", exact=False).first.wait_for()
        elif label == "Governance":
            page.get_by_placeholder("New workspace name").fill("Northstar Review")
            button("Create workspace").click()
            main.get_by_text("Northstar Review", exact=False).first.wait_for()
        elif label == "Evaluations":
            button("Run Benchmark").click()
            page.get_by_text("Launch Benchmark Evaluation Run", exact=False).first.wait_for()
            button("Cancel").click()
        elif label == "Observability":
            button("Refresh Telemetry").click()
            page.get_by_placeholder("Filter events...").fill("login")
        elif label == "Security and integrations":
            button("Refresh status").click()
            main.get_by_text("Docling", exact=False).first.wait_for()
        elif label == "Approvals":
            page.get_by_title("Refresh approvals").click()
            main.get_by_text("No approval requests in this view").wait_for()
        elif label == "Knowledge Hub":
            main.get_by_role("heading", name="Knowledge Hub", exact=True).wait_for()
        assert len(main.inner_text().strip()) > 55

    def run(name, action):
        try:
            action()
            print("PASS", name, flush=True)
            results[name] = True
        except Exception as exc:
            results[name] = False
            print("FAIL", name, str(exc)[:240], page.locator("body").inner_text()[-250:], flush=True)
            page.keyboard.press("Escape")
        page.screenshot(path=str(out / (name + ".png")))
        (out / "checks.json").write_text(json.dumps({"checks": results, "errors": errors}, indent=2))

    def chat():
        visit("Chat")
        main.locator("input[type=file]").set_input_files("demo_assets/P402_limits.txt")
        main.get_by_text("Attached & indexed:", exact=False).first.wait_for(timeout=120000)
        main.locator("textarea").fill(
            "According to P402_limits.txt, what is the bearing temperature limit for P-402? Cite the document."
        )
        button("Send message").click()
        main.get_by_text("CITATIONS VERIFIED", exact=False).first.wait_for(timeout=240000)
        assert "75" in main.inner_text()
        button(re.compile(r"^P402_limits\.txt", re.I)).first.click()
        page.get_by_text("Citation & Grounding Inspector").first.wait_for()
        page.get_by_title("Open this exact chunk in the Knowledge Hub inspector").click()
        page.get_by_text("Chunk Inspector: P402_limits.txt").first.wait_for()
        assert "75" in page.locator("body").inner_text()
        page.reload()
        page.get_by_label("Chat", exact=True).wait_for()
        main.get_by_text("CITATIONS VERIFIED", exact=False).first.wait_for()

    def rename():
        page.locator('summary[aria-label^="Manage "]').first.click()
        page.once("dialog", lambda d: d.accept("Source review"))
        button("Rename").first.click()
        page.get_by_title("Source review", exact=True).wait_for()
        page.reload()
        page.get_by_title("Source review", exact=True).wait_for()
        main.get_by_text("CITATIONS VERIFIED", exact=False).first.wait_for()

    def library():
        visit("Deliverables")
        main.get_by_label("Filter files").fill("pump_findings")
        main.get_by_text("pump_findings.docx", exact=True).wait_for()
        with page.expect_download() as event:
            main.get_by_role("button", name="Download", exact=True).click()
        event.value.save_as(out / "library.docx")
        assert (out / "library.docx").read_bytes() == (out / "pump.docx").read_bytes()
        button("Open chat").click()
        main.get_by_text("CITATIONS VERIFIED", exact=False).first.wait_for()
        assert "75" in main.inner_text()

    def export():
        visit("Chat")
        button("Create a file").click()
        form = page.get_by_role("dialog")
        assert "75" in form.locator("textarea").input_value()
        form.get_by_label("Title").fill("Pump Findings")
        button("Export manually").click()
        with page.expect_download() as event:
            button("Download").first.click()
        from docx import Document

        report = out / "pump.docx"
        event.value.save_as(report)
        text = " ".join(p.text for p in Document(report).paragraphs)
        assert "75" in text and "p402_limits.txt" in text.lower()
        page.locator('button[aria-label="New chat"]').click()
        assert "Attached & indexed" not in main.inner_text()
        button("Create a file").click()
        assert not form.locator("textarea").input_value()
        form.get_by_label("Format").select_option("xlsx")
        form.get_by_label("Title").fill("Readings")
        form.locator("textarea").fill("Asset\tReading\nP-402\t79.4")
        button("Export manually").click()
        with page.expect_download() as event:
            button("Download").first.click()
        from openpyxl import load_workbook

        event.value.save_as(out / "readings.xlsx")
        sheet = load_workbook(out / "readings.xlsx").active
        assert sheet["A2"].value == "P-402" and float(sheet["B2"].value) == 79.4
        page.locator('button[aria-label="New chat"]').click()
        button("Create a file").click()
        form.get_by_label("Format").select_option("pptx")
        form.get_by_label("Title").fill("Pump Review")
        form.locator("textarea").fill("P-402 measured 79.4 C")
        button("Export manually").click()
        with page.expect_download() as event:
            button("Download").first.click()
        from pptx import Presentation

        event.value.save_as(out / "pump.pptx")
        slides = Presentation(out / "pump.pptx").slides
        assert any("79.4" in getattr(shape, "text", "") for slide in slides for shape in slide.shapes)

    def telemetry():
        visit("Data and Telemetry")
        main.locator("input[type=file]").set_input_files("demo_assets/P402_readings.csv")
        main.get_by_text("indexed 'P402_readings.csv'", exact=False).first.wait_for(timeout=60000)
        assert main.locator("polyline").count() >= 2
        assert "79.4" in main.inner_text() and "57.2" in main.inner_text()

    def sandbox():
        visit("Tools and Math")
        main.get_by_label("Formula").fill("123*345")
        button("Calculate").click()
        main.locator("pre").filter(has_text=re.compile(r"^42435(?:[.]0+)?$")).first.wait_for()
        if postgres:
            assert main.locator("details").count() == 0
            return
        main.get_by_text("Run Python in Docker", exact=False).last.click()
        main.locator("textarea").first.fill("print(123 * 345)")
        button("Run in Isolated Docker Container").click()
        main.locator("details").get_by_text("42435", exact=False).first.wait_for(timeout=30000)

    def route():
        visit("Pipeline Inspector")
        main.locator("input").first.fill("Write Python code for a moving average")
        button("Test Route").click()
        main.get_by_text("Selected Model", exact=False).first.wait_for()

    def assets():
        visit("Asset Registry")
        button("Seed Synthetic Demo Fleet").click()
        main.get_by_text("COMPRESSOR-003", exact=False).first.wait_for()
        page.get_by_role("button", name="Predictive Risk").first.click()
        main.get_by_text("Temp trend", exact=False).first.wait_for()

    def investigate():
        visit("Incident Investigation")
        page.get_by_label("Target Asset Code").fill("P-402")
        page.get_by_label("Observed Anomaly / Symptom").fill(
            "Bearing temperature reached 79.4 C. Compare against P402_limits.txt."
        )
        button("Execute Root-Cause Investigation").click()
        button("Export .pdf").or_(main.get_by_role("alert")).first.wait_for(timeout=180000)
        assert button("Export .pdf").is_visible()
        assert "Tool errors (" not in main.inner_text()
        review_required = "REVIEW EVIDENCE" in main.inner_text()
        button("Submit for HITL Approval").click()
        with page.expect_request("**/api/v1/approvals") as request:
            button("Submit Approval Request").click()
        assert request.value.post_data_json["session_id"].startswith("inv_")
        button("Reject").click()
        main.get_by_text("Reviewed by", exact=False).first.wait_for()
        visit("Incident Investigation")
        with page.expect_download() as event:
            button(".pdf").first.click()
        import pypdfium2 as pdf

        path = out / "incident.pdf"
        event.value.save_as(path)
        with pdf.PdfDocument(path) as doc:
            text = " ".join(" ".join(p.get_textpage().get_text_bounded() for p in doc).split())
            assert "P-402" in text and "4.4 C above the limit" in text and "P402_limits.txt" in text
            if review_required:
                assert "Root cause undetermined" in text

    def pdf_grounding():
        from app.artifacts.generator import ArtifactGenerator
        from app.artifacts.models import ReportSpec, TextBlock

        sample = ArtifactGenerator.generate_pdf(ReportSpec(
            title="Northwind inspection", filename="northwind.pdf",
            sections=[TextBlock(body="The calibration interval for gauge GX52 is 64 days.")],
        ), "synthetic_fixture")
        visit("Chat")
        page.locator('button[aria-label="New chat"]').click()
        main.locator("input[type=file]").set_input_files(sample)
        main.get_by_text("Attached & indexed:", exact=False).first.wait_for(timeout=120000)
        main.locator("textarea").fill("According to northwind.pdf, what is the calibration interval for gauge GX52? Cite the document.")
        button("Send message").click()
        main.get_by_text("CITATIONS VERIFIED", exact=False).first.wait_for(timeout=240000)
        assert "64" in main.inner_text()
        button(re.compile(r"^northwind\.pdf", re.I)).first.click()
        page.get_by_title("Open this exact chunk in the Knowledge Hub inspector").click()
        page.get_by_text("Chunk Inspector: northwind.pdf").first.wait_for()
        assert "64 days" in page.locator("body").inner_text()
        main.locator("pre").filter(has_text="64 days").first.wait_for()
        button("Close").click()
        button("Close chunk inspector").click()

    def vision():
        visit("Vision Inspection")
        main.locator("input[type=file]").set_input_files("eval/fixtures/ocr/table_pump_telemetry.png")
        button("Run Multimodal Inspection").click()
        main.locator("pre").filter(has_text="145.2").first.wait_for(timeout=180000)
        assert "P-101" in main.inner_text()
        visit("Chat")
        visit("Vision Inspection")
        main.get_by_text("table_pump_telemetry.png", exact=True).first.wait_for()

    for label in [
        "Operations Center",
        "Knowledge Hub",
        "Model Manager",
        "Approvals",
        "Evaluations",
        "Observability",
        "Governance",
        "Security and integrations",
    ]:
        run(label, lambda label=label: visit(label))
    for action in [route, sandbox, assets, chat, rename, export, library, telemetry, investigate, vision, pdf_grounding]:
        run("calculator_only" if postgres and action is sandbox else action.__name__, action)
    page.get_by_title("Logout").click()
    page.locator("#login-username").wait_for()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--postgres", action="store_true", help="Use a new disposable pgvector container")
    postgres = parser.parse_args().postgres
    out = Path(tempfile.mkdtemp(prefix=".completion-browser-", dir="eval")).resolve()
    print(out, flush=True)
    password = secrets.token_urlsafe(32)
    os.environ.update(
        DEBUG="false",
        DATABASE_BACKEND="postgres" if postgres else "sqlite",
        APP_ENV="production" if postgres else "testing",
        SANDBOX_ENABLED="false" if postgres else "true",
        SQLITE_DB_PATH=str(out / "review.db"),
        WORKSPACE_DIR=str(out),
        QDRANT_ENABLED="false",
        POSTGRES_PASSWORD=secrets.token_hex(32),
        OLLAMA_BASE_URL="http://127.0.0.1:11434",
        JWT_SECRET_KEY=secrets.token_hex(48),
    )
    if postgres:
        import atexit

        docker = shutil.which("docker")
        if not docker:
            raise RuntimeError("Docker CLI required for --postgres")
        container = subprocess.check_output([
            docker, "run", "--rm", "-d", "--pull=never", "-e", "POSTGRES_PASSWORD",
            "-p", "127.0.0.1::5432", "pgvector/pgvector:pg16",
        ], text=True).strip()
        atexit.register(subprocess.run, [docker, "stop", container], check=True)
        port_mapping = subprocess.check_output([docker, "port", container, "5432"], text=True)
        os.environ.update(POSTGRES_HOST="127.0.0.1", POSTGRES_USER="postgres",
                          POSTGRES_DB="postgres", POSTGRES_PORT=port_mapping.strip().rsplit(":", 1)[1])
        for _ in range(45):
            if subprocess.run([docker, "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                              capture_output=True).returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Disposable PostgreSQL startup failed")
        executable = Path(sys.executable).with_name("alembic.exe" if os.name == "nt" else "alembic")
        subprocess.run([str(executable), "upgrade", "head"], check=True)
    policy = asyncio.get_event_loop_policy()
    try:
        if postgres and sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        asyncio.run(seed())
    finally:
        asyncio.set_event_loop_policy(policy)
    results, errors = {}, []
    with (out / "backend.log").open("w") as log:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "scripts.serve", "--port", str(port)],
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(90):
                assert server.poll() is None
                try:
                    if httpx.get(url + "/ready", trust_env=False).json()["ollama"] == "ok":
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("Local services unavailable")
            if not postgres:
                import sqlite3

                with sqlite3.connect(out / "review.db") as conn:
                    row = conn.execute("SELECT status,stage,error_message FROM ingestion_jobs WHERE filename='interrupted.txt'").fetchone()
                    assert row and row[:2] == ("failed", "Interrupted") and "Upload" in row[2], row
                    results["interrupted_job_startup"] = True
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                review(browser.new_page(viewport={"width": 1440, "height": 900}))
                browser.close()
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)
    print(results, errors)
    sys.exit(int(bool(errors) or not all(results.values())))
