@echo off
chcp 65001 >nul
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set QT_QPA_PLATFORM=offscreen
python scripts\run_test_procedure.py
pause
