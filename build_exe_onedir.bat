@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" tools\build.py --onedir
) else (
    python tools\build.py --onedir
)
if errorlevel 1 echo Build failed. Install requirements.txt in a Python virtual environment first.
pause
