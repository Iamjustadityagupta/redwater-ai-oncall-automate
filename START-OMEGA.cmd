@echo off
cd /d "%~dp0"
py -3.12 -c "import sys" >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 start.py
 goto done
:fallback
python start.py
:done
pause
