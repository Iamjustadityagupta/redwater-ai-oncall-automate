@echo off
setlocal
cd /d "%~dp0"
python -S -m evaluation.chaos
if errorlevel 1 (
  echo One or more drills failed. Inspect runs\chaos\metrics.json.
  pause
  exit /b 1
)
start "" "%CD%\runs\chaos\index.html"
