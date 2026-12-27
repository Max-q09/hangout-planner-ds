@echo off
setlocal
cd /d "%~dp0"
if not defined W3_ENGINE if not exist "planner\service.py" set "W3_ENGINE=stub"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>&1
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
  if errorlevel 1 goto fail
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys; sys.exit(int(sys.version_info[:2] < (3,11)))"
if errorlevel 1 (
  echo Use Python 3.11 or newer. Tested with Python 3.12.
  goto fail
)
"%PY%" -m pip install --disable-pip-version-check -q -r requirements-w2.txt
if errorlevel 1 goto fail
if not defined W3_ENGINE set "W3_ENGINE=planner"
:menu
echo.
echo Bengaluru Hangout Planner    W2    %W3_ENGINE%
echo 1  Run the four-person demo in temporary storage
echo 2  Start the local API with persistent storage
echo 3  Seed a new database with 12 users and print their password
echo 4  Run W2 tests
echo 5  Select a planning mode
echo 6  Exit
choice /c 123456 /n /m "Select 1-6: "
if errorlevel 6 exit /b 0
if errorlevel 5 goto toggle
if errorlevel 4 goto tests
if errorlevel 3 goto seed
if errorlevel 2 goto serve
"%PY%" -m w2.demo
goto menu
:tests
"%PY%" -m pytest -q tests/test_w2_api.py tests/test_w2_chat.py tests/test_w2_structures.py
goto menu
:seed
"%PY%" -m w2.seed
goto menu
:serve
echo Open http://127.0.0.1:8000/docs in a browser. Press Ctrl+C to stop.
"%PY%" -m uvicorn w2.api:app --host 127.0.0.1 --port 8000 --workers 1 --timeout-graceful-shutdown 2
goto menu
:toggle
echo 1 W2 stub    2 Default W3    3 Alternate W3
choice /c 123 /n /m "Select 1-3: "
if errorlevel 3 goto alternate
if errorlevel 2 goto planner
set "W3_ENGINE=stub"
goto menu
:alternate
if not exist "backend\w3\recommendation.py" goto missing
set "W3_ENGINE=alternate"
goto menu
:planner
if not exist "planner\service.py" goto missing
set "W3_ENGINE=planner"
goto menu
:missing
echo This mode requires the team repository. W2 works alone in stub mode.
goto menu
:fail
echo Could not set up W2. Check Python and the pip error above.
pause
exit /b 1
