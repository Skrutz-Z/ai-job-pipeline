@echo off
rem Starts JobPipe with your real data in the background (no window stays open).
rem Running it again stops the copy that is already running first. Stop it from the dashboard: Settings, Stop server.
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"
set "PYW="
where pyw >nul 2>nul && set "PYW=pyw -3"
if not defined PYW where pythonw >nul 2>nul && set "PYW=pythonw"
if not defined PYW (
  echo Python 3.10 or newer is needed: https://www.python.org/downloads/
  pause
  exit /b 1
)
start "" %PYW% -m jobpipe --db jobpipe-live.db serve --port 8767 --visible-browser
echo JobPipe is starting in the background at http://127.0.0.1:8767/ - use the tab you already have open.
timeout /t 3 >nul
