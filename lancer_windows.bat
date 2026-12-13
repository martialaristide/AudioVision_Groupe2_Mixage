@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (echo Executez d'abord installer_windows.bat & pause & exit /b 1)
call .venv\Scripts\activate.bat
start "" pythonw -m module_mixage gui demo\projet_demo.avproj
