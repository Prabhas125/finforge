@echo off
setlocal
cd /d "%~dp0"
title Lendwell - Local Server (keep open)
set PYTHONUNBUFFERED=1
echo Starting Lendwell from %CD%
set "RUN=python"
if exist ".venv\Scripts\python.exe" set "RUN=.venv\Scripts\python.exe"
"%RUN%" -c "import sys; assert sys.version_info.major == 3" >nul 2>nul
if errorlevel 1 set "RUN=py"
"%RUN%" -c "import sys; assert sys.version_info.major == 3" >nul 2>nul
if errorlevel 1 (
 echo Install Python 3.13 and add Python to PATH, then launch again.
 pause
 exit /b 1
)
"%RUN%" -c "import flask, numpy, cryptography, requests, google.auth, google.genai, httpx, dotenv, mysql.connector, sklearn, pymupdf, cv2" >nul 2>nul
if errorlevel 1 (
 echo Python dependencies are missing. Installing requirements in the local virtual environment...
 if not exist ".venv\Scripts\python.exe" "%RUN%" -m venv .venv
 if errorlevel 1 goto fail
 ".venv\Scripts\python.exe" -m pip install -r requirements.txt
 if errorlevel 1 goto fail
 set "RUN=.venv\Scripts\python.exe"
)
if not exist "runtime\settings.env" (
 "%RUN%" configure.py
 if errorlevel 1 goto fail
)
"%RUN%" -u launch.py
if errorlevel 1 goto fail
echo Launcher finished. If an existing server was detected, it is still running.
pause
exit /b 0
:fail
echo Launch failed. The error above explains why. Run Check-Server.cmd for diagnostics.
pause
exit /b 1
