@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "GROUPMEET_PY=python"
if exist ".venv\Scripts\python.exe" set "GROUPMEET_PY=%~dp0.venv\Scripts\python.exe"
"%GROUPMEET_PY%" -c "import flask, werkzeug; from groupmeet.db import pymysql" 2>nul
if errorlevel 1 (
    echo 未找到 Python 或项目依赖，请按 README.md 的首次启动步骤安装。
    pause
    exit /b 1
)
if exist "instance\mysql-server.json" goto start_project_mysql
if exist "instance\mysql.json" goto prepare_database
:start_project_mysql
"%GROUPMEET_PY%" tools\setup_mysql.py
if errorlevel 1 (
    pause
    exit /b 1
)
:prepare_database
"%GROUPMEET_PY%" tools\prepare_database.py
if errorlevel 1 (
    pause
    exit /b 1
)
if not exist "groupmeet\static\vue\index.html" (
    echo 请先在 frontend 目录执行 npm ci 和 npm run build。
    pause
    exit /b 1
)
echo 请在浏览器打开 http://127.0.0.1:5000
echo 关闭本窗口或按 Ctrl+C 停止系统。
"%GROUPMEET_PY%" run.py
if errorlevel 1 pause
