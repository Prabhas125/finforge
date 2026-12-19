@echo off
setlocal
cd /d "%~dp0"
set "RUN=python"
if exist ".venv\Scripts\python.exe" set "RUN=.venv\Scripts\python.exe"
"%RUN%" -c "import sys; assert sys.version_info.major == 3" >nul 2>nul
if errorlevel 1 set "RUN=py"
"%RUN%" -u check_setup.py --server-only
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
