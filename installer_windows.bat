@echo off
chcp 65001 >nul
rem Installation du module de mixage (groupe 2) sous Windows 10/11
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -m venv .venv || (echo [ERREUR] Python 3.10+ est requis : https://www.python.org/downloads/ & pause & exit /b 1)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-dev.txt || (echo [ERREUR] Installation des dependances impossible & pause & exit /b 1)
where ffmpeg >nul 2>nul || echo [INFO] FFmpeg systeme absent : la copie fournie par imageio-ffmpeg sera utilisee.
python scripts\generate_demo.py
echo.
echo Installation terminee. Lancez lancer_windows.bat
pause
