@echo off
rem Starts JobPipe with your real data (jobpipe.db), no demo. The browser route window is visible.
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
echo Starting JobPipe with your real data. Leave this window open; close it to stop.
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8767/"
%PY% -m jobpipe --db jobpipe-live.db serve --port 8767 --visible-browser
pause
