@echo off
rem PenLocus - GNU AGPL v3 only. See NOTICE for section 7(b) attribution.
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "run_paperink.py"
) else (
    python "run_paperink.py"
)
if errorlevel 1 pause
