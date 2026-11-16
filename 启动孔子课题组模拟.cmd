@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "GROUPMEET_PY=python"
if exist ".venv\Scripts\python.exe" set "GROUPMEET_PY=%~dp0.venv\Scripts\python.exe"
"%GROUPMEET_PY%" tools\run_simulation.py --scenario confucius
if errorlevel 1 pause
