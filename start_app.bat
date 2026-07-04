@echo off
setlocal

cd /d "%~dp0"

echo Starting inventory shipping planner...
echo URL: http://127.0.0.1:8502/
echo.

start "" "http://127.0.0.1:8502/"
".\.venv\Scripts\streamlit.exe" run app.py --server.address 127.0.0.1 --server.port 8502

pause
