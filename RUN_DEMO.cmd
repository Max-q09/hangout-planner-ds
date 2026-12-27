@echo off
rem Starts the backend and the phone UI on this laptop for the three-phone demo.
rem Phones join the same Wi-Fi or hotspot and scan the QR code this prints.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>&1
  if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements-w2.txt
if errorlevel 1 goto fail

where npm >nul 2>&1
if errorlevel 1 (
  echo Install Node.js 18 or newer from nodejs.org, then run this again.
  goto fail
)
if not exist "frontend\node_modules" (
  pushd frontend
  call npm install
  if errorlevel 1 goto fail
  popd
)

rem Demo data lives in its own file. Delete w2\local\demo.json to start with nobody signed up.
if not defined W2_STATE set "W2_STATE=w2\local\demo.json"
start "Hangout API (close to stop)" ".venv\Scripts\python.exe" -m uvicorn w2.api:app --host 127.0.0.1 --port 8000 --workers 1 --timeout-graceful-shutdown 2

pushd frontend
call npm run demo
popd
exit /b 0

:fail
echo Setup failed. See the error above.
pause
exit /b 1
