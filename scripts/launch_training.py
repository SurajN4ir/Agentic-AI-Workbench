"""Isolated, loopback-only training profiles for synthetic documents."""

import asyncio
import os
import secrets
import sys
from pathlib import Path


async def initialize(root: Path) -> None:
    from app.database import AsyncSessionLocal, engine, init_db
    from app.identity.models import User
    from app.identity.service import hash_password
    from sqlalchemy import select

    await init_db()
    try:
        async with AsyncSessionLocal() as db:
            if await db.scalar(select(User.id).limit(1)) is not None:
                print("Use the training passwords from first launch.", flush=True)
                return
            passwords = {}
            for role in ("admin", "analyst", "user"):
                password = secrets.token_urlsafe(12) + "!7Aa"
                passwords[role] = password
                db.add(User(username=role, name=f"Training {role}", role=role,
                            password_hash=hash_password(password), must_change_password=False))
            await db.commit()
            print(f"Training only. Save these first-launch logins privately. Data in {root}")
            for role, password in passwords.items():
                print(role, password, flush=True)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    root = Path("eval/.completion-training").resolve()
    root.mkdir(exist_ok=True)
    os.environ.update(
        DATABASE_BACKEND="sqlite", SQLITE_DB_PATH=str(root / "training.db"),
        WORKSPACE_DIR=str(root), APP_ENV="testing", DEBUG="false",
        POSTGRES_PASSWORD=secrets.token_hex(32), JWT_SECRET_KEY=secrets.token_hex(48),
        OLLAMA_BASE_URL="http://127.0.0.1:11434", QDRANT_ENABLED="false",
        DOCUMENT_PARSER_BACKEND="native", OCR_ENGINE="tesseract", SANDBOX_ENABLED="false",
    )
    asyncio.run(initialize(root))
    from scripts.serve import main

    sys.argv = [sys.argv[0], "--port", "8004"]
    main()
