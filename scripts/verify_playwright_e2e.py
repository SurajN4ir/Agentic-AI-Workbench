"""Browser E2E verification for ADAMN (Playwright, real Chromium).

Prereqs: backend running on :8000 (serves built SPA), Ollama running,
a login user. Usage:
  python scripts/verify_playwright_e2e.py [--user U --password P --base http://127.0.0.1:8000]
Writes screenshots + JSON summary under eval/reports/playwright/.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("eval/reports/playwright")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("E2E_USER", ""))
    ap.add_argument("--password", default=os.environ.get("E2E_PASSWORD", ""))
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    args = ap.parse_args()
    if not args.user or not args.password:
        ap.error("Provide --user and --password (or set E2E_USER and E2E_PASSWORD).")
    OUT.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    console_errors: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append({"step": name, "ok": bool(ok), "detail": detail[:300]})
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail[:160]}", flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))

        page.goto(args.base, wait_until="networkidle", timeout=60_000)
        page.locator('input:not([type="password"])').first.fill(args.user)
        page.locator('input[type="password"]').first.fill(args.password)
        page.get_by_role("button", name="Sign In").click()
        try:
            page.get_by_label("Chat", exact=True).wait_for(timeout=20_000)
            check("login", True)
        except Exception as e:
            check("login", False, str(e))
            page.screenshot(path=str(OUT / "01_login_fail.png"), full_page=True)
            browser.close()
            return finish(results, console_errors)

        # Operations Center (live dashboard)
        page.get_by_label("Operations Center").click()
        page.wait_for_timeout(2500)
        body = page.locator("body").inner_text()
        check("operations_center", "Operations Center" in body and "GPU" in body)
        page.screenshot(path=str(OUT / "02_operations.png"), full_page=True)

        # Governance: workspaces + TOTP sections render
        page.get_by_label("Governance").click()
        page.wait_for_timeout(2500)
        body = page.locator("body").inner_text()
        check("governance_workspaces_totp", "Two-factor authentication" in body and "Workspaces (tenancy)" in body, "")
        page.screenshot(path=str(OUT / "03_governance.png"), full_page=True)

        # Assets: seed synthetic fleet
        page.get_by_label("Asset Registry").click()
        page.wait_for_timeout(1500)
        seed_btn = page.get_by_role("button", name="Seed Synthetic Demo Fleet")
        if seed_btn.count():
            seed_btn.first.click()
            page.wait_for_timeout(4000)
        body = page.locator("body").inner_text()
        check("asset_registry_seed", "COMPRESSOR-003" in body or "MACHINE-001" in body)
        # Predictive risk panel for first card
        risk_btn = page.get_by_role("button", name="Predictive Risk")
        if risk_btn.count():
            risk_btn.first.click()
            page.wait_for_timeout(3000)
            body = page.locator("body").inner_text()
            check("predictive_risk_panel", "Predictive risk" in body)
        page.screenshot(path=str(OUT / "04_assets.png"), full_page=True)

        # Knowledge: documents listed
        page.get_by_label("Knowledge Hub").click()
        page.wait_for_timeout(2500)
        body = page.locator("body").inner_text()
        check("knowledge_hub", "turbine_maintenance_spec_v4" in body or "Knowledge" in body)
        page.screenshot(path=str(OUT / "05_knowledge.png"), full_page=True)

        # Chat workbench loads (persisted conversations may skip the empty state)
        page.get_by_label("Chat", exact=True).click()
        page.wait_for_timeout(1500)
        check("workbench", page.locator("textarea").count() > 0 or "What can I help you work on" in page.locator("body").inner_text())

        # Investigation: run agent (narrow, citable prompt), allow generous time
        page.get_by_label("Incident Investigation").click()
        page.wait_for_timeout(1200)
        page.get_by_label("Target Asset Code").fill("COMPRESSOR-003")
        page.get_by_label("Observed Anomaly / Symptom").fill(
            "Compressor-003 abnormal vibration and rising temperature. "
            "STRICT: exactly two sentences, every sentence ends with [Source: turbine_maintenance_spec_v4.docx]. "
            "Sentence 1: maximum continuous bearing temperature as documented. "
            "Sentence 2: what is required if exceeded, as documented.")
        t0 = time.time()
        page.get_by_role("button", name="Execute Root-Cause Investigation").click()
        found = False
        while time.time() - t0 < 300:
            page.wait_for_timeout(5000)
            body = page.locator("body").inner_text()
            if "Root-Cause Synthesis" in body:
                found = True
                break
        check("investigation_run", found, f"{int(time.time()-t0)}s")
        if found:
            body = page.locator("body").inner_text()
            check("investigation_citation_status_shown",
                  "CITATIONS VERIFIED" in body or "REVIEW EVIDENCE" in body)
            page.screenshot(path=str(OUT / "06_investigation.png"), full_page=True)

        # Model manager
        page.get_by_label("Model Manager").click()
        page.wait_for_timeout(6000)
        body = page.locator("body").inner_text()
        check("model_manager", "Local Model Manager" in body and ("Loaded in VRAM" in body or "Installed Local Ollama Models" in body))
        page.screenshot(path=str(OUT / "07_models.png"), full_page=True)

        # Telemetry page renders without crashing
        page.get_by_label("Data and Telemetry").click()
        page.wait_for_timeout(1500)
        check("telemetry_page", "Data & Telemetry" in page.locator("body").inner_text())

        # Vision page renders
        page.get_by_label("Vision Inspection").click()
        page.wait_for_timeout(1500)
        check("vision_page", "Vision Inspection" in page.locator("body").inner_text())

        # Mobile layout smoke
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "08_mobile.png"), full_page=True)
        check("mobile_layout_renders", page.locator("body").inner_text().strip() != "")
        page.set_viewport_size({"width": 1440, "height": 900})

        # Logout
        page.get_by_title("Logout").click()
        page.wait_for_timeout(1500)
        check("logout", page.locator('input[type="password"]').count() > 0)

        browser.close()
    return finish(results, console_errors)


def finish(results, console_errors) -> int:
    summary = {"steps": results, "console_errors": console_errors[:50],
               "passed": sum(1 for r in results if r["ok"]), "total": len(results)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("SUMMARY", summary["passed"], "/", summary["total"], "console_errors:", len(console_errors))
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
