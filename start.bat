@echo off
rem Starts the JobPipe dashboard, worker and scheduler on http://127.0.0.1:8766/
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3.10 or newer is needed: https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Starting JobPipe. Leave this window open; close it to stop.
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8766/"
%PY% -m jobpipe --db demo.db serve --demo
pause
