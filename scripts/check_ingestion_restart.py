"""Interrupt one synthetic SQLite upload in a disposable local server, then restart."""
import asyncio
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


async def seed(password: str) -> None:
    from app.database import AsyncSessionLocal, engine, init_db
    from app.identity.models import User
    from app.identity.service import hash_password

    await init_db()
    async with AsyncSessionLocal() as db:
        db.add(User(username="restart", name="Synthetic tester", role="admin",
                    password_hash=hash_password(password), must_change_password=False))
        await db.commit()
    await engine.dispose()


def main() -> None:
    root = Path(tempfile.mkdtemp(dir="eval", prefix=".completion-restart-")).resolve()
    print(root, flush=True)
    database = root / "isolated.db"
    os.environ.update(APP_ENV="testing", DATABASE_BACKEND="sqlite", SQLITE_DB_PATH=str(database),
                      WORKSPACE_DIR=str(root), QDRANT_ENABLED="false", DEBUG="false",
                      OLLAMA_BASE_URL="http://127.0.0.1:11434", SANDBOX_ENABLED="false",
                      DOCUMENT_PARSER_BACKEND="native", JWT_SECRET_KEY=secrets.token_hex(48),
                      POSTGRES_PASSWORD=secrets.token_hex(32))
    password = secrets.token_urlsafe(30)
    asyncio.run(seed(password))
    for phase in ("upload", "restart"):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with (root / (phase + ".log")).open("w") as log, httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=25
        ) as client:
            server = subprocess.Popen([sys.executable, "-m", "scripts.serve", "--port", str(port)],
                                      stdout=log, stderr=log)
            try:
                for _ in range(120):
                    assert server.poll() is None
                    try:
                        if client.get("/health").is_success:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.5)
                else:
                    raise RuntimeError("Local test server did not start")
                login = client.post("/api/v1/auth/login", json={"username": "restart", "password": password})
                login.raise_for_status()
                client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
                if phase == "upload":
                    data = "".join(f"Gauge GX{i} inspection in bay {i}.\\n" for i in range(2000))
                    result = client.post("/api/v1/knowledge/upload-async",
                                         files={"file": ("synthetic.txt", data, "text/plain")})
                    assert result.status_code == 202, result.status_code
                    job = result.json()["id"]
                else:
                    result = client.get("/api/v1/knowledge/jobs/" + job).raise_for_status().json()
                    assert result["status"] == "failed" and result["stage"] == "Interrupted"
                    assert "Upload" in result["error_message"]
                    print("After restart", result["status"], result["stage"], result["error_message"])
            finally:
                if server.poll() is None:
                    server.terminate()
                    server.wait(timeout=20)
        if phase == "upload":
            with sqlite3.connect(database) as db:
                status, path = db.execute("SELECT status,stored_path FROM ingestion_jobs").fetchone()
                assert status in ("queued", "processing"), status
                assert Path(path).resolve().is_relative_to(root) and Path(path).read_text() == data
                print("Interrupted", status, "with original preserved", flush=True)


if __name__ == "__main__":
    main()
