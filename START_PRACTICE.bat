@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "frontend\dist\index.html" goto setup
if not defined GARAK_PYTHON_EXECUTABLE if exist "eval\phase-master-2026-12-08\garak-venv\Scripts\python.exe" set "GARAK_PYTHON_EXECUTABLE=%CD%\eval\phase-master-2026-12-08\garak-venv\Scripts\python.exe"
".venv\Scripts\python.exe" -m scripts.launch_submission --practice
if errorlevel 1 goto failed
exit /b 0
:setup
echo Follow SUBMISSION.md to install dependencies and build the interface.
:failed
pause
exit /b 1
