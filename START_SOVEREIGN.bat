@echo off
cd /d "d:\AGENTIC AI MAJOR PROJECT"
start "SovereignBackend" /B ".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
timeout /t 12 /nobreak
start "SovereignFrontend" /B cmd /c "cd /d frontend && npm run dev -- --host 127.0.0.1 --port 3000"
echo Services started. Open: http://localhost:3000
echo Sign in using credentials provisioned via scripts\setup_admin.py or .env.
