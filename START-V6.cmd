@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env >nul
python -m oncall doctor --probe-local --resources
python start.py
pause
