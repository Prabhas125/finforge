@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
 echo Install Python 3.13 and add Python to PATH, then launch again.
 pause
 exit /b 1
)
set "RUN=python"
if exist ".venv\Scripts\python.exe" set "RUN=.venv\Scripts\python.exe"
"%RUN%" -c "import flask, numpy, cryptography" >nul 2>nul
if errorlevel 1 (
 python -m venv .venv
 if errorlevel 1 goto fail
 ".venv\Scripts\python.exe" -m pip install -r requirements.txt
 if errorlevel 1 goto fail
 set "RUN=.venv\Scripts\python.exe"
)
"%RUN%" launch.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Launch failed. See README.md for manual setup.
pause
exit /b 1
