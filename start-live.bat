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
echo JobPipe is running at http://127.0.0.1:8767/ - use the tab you already have open. Leave this window open; close it to stop.
%PY% -m jobpipe --db jobpipe-live.db serve --port 8767 --visible-browser
if errorlevel 1 pause
