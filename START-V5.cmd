@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env >nul
python -m oncall doctor --probe-local
python start.py
pause
