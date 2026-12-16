"""Start the built workbench on loopback and check the required local services."""

import argparse
import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from app.config import get_settings


async def seed_demo(password: str | None = None) -> None:
    from app.database import AsyncSessionLocal, engine, init_db
    from app.identity.models import User
    from app.identity.service import hash_password
    from sqlalchemy import select

    await init_db()
    async with AsyncSessionLocal() as db:
        if await db.scalar(select(User.id).limit(1)) is None:
            if password is None:
                from scripts.setup_admin import prompt_password

                print("First start. Choose the password for practice admin 'demo'.")
                print("Use 12+ characters including uppercase, lowercase, a digit and a special character.")
                password = prompt_password("Practice password")
            db.add(User(username="demo", name="Demo reviewer", role="admin",
                    password_hash=hash_password(password), must_change_password=False))
            await db.commit()
    await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true", help="Fresh isolated SQLite workspace on port 8002")
    modes.add_argument("--practice", action="store_true", help="Reusable local SQLite profiles on port 8003")
    args = parser.parse_args()
    port = "8003" if args.practice else "8002" if args.demo else "8000"
    url = f"http://127.0.0.1:{port}"
    if args.demo or args.practice:
        root = (Path("eval/.completion-practice") if args.practice else
                Path(tempfile.mkdtemp(prefix=".completion-demo-", dir="eval"))).resolve()
        root.mkdir(exist_ok=True)
        os.environ.update(
            DATABASE_BACKEND="sqlite", SQLITE_DB_PATH=str(root / "demo.db"), WORKSPACE_DIR=str(root),
            DEBUG="false", POSTGRES_PASSWORD=secrets.token_hex(32), JWT_SECRET_KEY=secrets.token_hex(48),
            OLLAMA_BASE_URL="http://127.0.0.1:11434", QDRANT_ENABLED="false",
            DOCUMENT_PARSER_BACKEND="native", OCR_ENGINE="tesseract",
        )
        get_settings.cache_clear()
        password = secrets.token_urlsafe(18) if args.demo else None
        asyncio.run(seed_demo(password))
    endpoint = get_settings().ollama_base_url.rstrip("/")
    if urlsplit(endpoint).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("This demo launcher requires a loopback Ollama endpoint.")
    if not Path("frontend/dist/index.html").is_file():
        raise RuntimeError("Build the frontend first with npm --prefix frontend run build.")
    with httpx.Client(timeout=3, trust_env=False) as client:
        for attempt in range(30):
            try:
                response = client.get(endpoint + "/api/tags")
                response.raise_for_status()
                break
            except httpx.ConnectError:
                if attempt == 0:
                    executable = shutil.which("ollama")
                    if not executable:
                        raise RuntimeError("Install Ollama or start the local service first.") from None
                    subprocess.Popen(
                        [executable, "serve"],
                        env={**os.environ, "OLLAMA_NO_CLOUD": "1", "OLLAMA_HOST": endpoint},
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                time.sleep(1)
        else:
            raise RuntimeError("Ollama did not start. Check OLLAMA_BASE_URL.")
        models = json.loads(Path("models_config.json").read_text())["models"]
        missing = {model["tag"] for model in models.values()} - {m["name"] for m in response.json()["models"]}
        if missing:
            raise RuntimeError(f"Missing configured Ollama models: {sorted(missing)}")
        server = subprocess.Popen(
            [sys.executable, "-m", "scripts.serve", "--port", port]
        )
        try:
            for _ in range(90):
                if server.poll() is not None:
                    raise RuntimeError(f"Backend exited during startup. Check port {port} and the database.")
                try:
                    ready = client.get(url + "/ready").json()
                    if ready.get("database") == ready.get("ollama") == "ok" and 'id="root"' in client.get(url).text:
                        print(f"Workbench ready at {url}  |  Ctrl+C to stop", flush=True)
                        if args.practice:
                            print("Sign in with your practice account. First administrator: demo", flush=True)
                        if args.demo:
                            print(f"Synthetic workspace {root}\nUsername demo\nPassword {password}", flush=True)
                        return server.wait()
                except (httpx.HTTPError, ValueError):
                    pass
                time.sleep(1)
            raise RuntimeError("Readiness check failed. Check database and Ollama.")
        except KeyboardInterrupt:
            return 0
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)


if __name__ == "__main__":
    sys.exit(main())
