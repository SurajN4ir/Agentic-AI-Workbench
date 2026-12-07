@echo off
cd /d "d:\AGENTIC AI MAJOR PROJECT"
start "SovereignBackend" /B ".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
timeout /t 12 /nobreak
start "SovereignFrontend" /B cmd /c "cd /d frontend && npm run dev -- --host 127.0.0.1 --port 3000"
echo Services started. Open: http://localhost:3000
echo First-time admin setup:
echo   1. Copy .env.example to .env and set POSTGRES_PASSWORD and JWT_SECRET_KEY
echo   2. Run: .venv\Scripts\alembic.exe upgrade head
echo   3. Run interactively: .venv\Scripts\python.exe scripts\setup_admin.py
