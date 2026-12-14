@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist ".env" goto setup
if not exist "frontend\node_modules" goto setup
call npm --prefix frontend run build
if errorlevel 1 goto failed
if not defined GARAK_PYTHON_EXECUTABLE if exist "eval\phase-master-2026-12-08\garak-venv\Scripts\python.exe" set "GARAK_PYTHON_EXECUTABLE=%CD%\eval\phase-master-2026-12-08\garak-venv\Scripts\python.exe"
".venv\Scripts\python.exe" -m scripts.launch_submission
if errorlevel 1 goto failed
exit /b 0
:setup
echo Follow the setup steps in README.md before starting the workbench.
:failed
echo Startup failed. Review the error above.
pause
exit /b 1
