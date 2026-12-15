@echo off
setlocal
cd /d "%~dp0"
title AEGIS - Checkout Recovery
python start.py --recover
if errorlevel 1 pause
