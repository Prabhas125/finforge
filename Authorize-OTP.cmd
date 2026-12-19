@echo off
setlocal
cd /d "%~dp0"
set "RUN=python"
if exist ".venv\Scripts\python.exe" set "RUN=.venv\Scripts\python.exe"
"%RUN%" configure.py --authorize-otp
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
