@echo off
setlocal
cd /d "%~dp0"
echo Training workspace at http://127.0.0.1:8004 - keep this window open
".venv\Scripts\python.exe" -m scripts.launch_training
if errorlevel 1 pause
