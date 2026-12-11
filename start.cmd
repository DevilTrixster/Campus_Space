@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
    if errorlevel 1 (
        py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
        if errorlevel 1 goto python_missing
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 goto failed
)
if exist "vendor\*.whl" (
    ".venv\Scripts\python.exe" -m pip --disable-pip-version-check install --no-index --find-links vendor -r requirements.txt
) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" manage.py migrate --noinput
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8000/ in your browser.
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000
if errorlevel 1 goto failed
exit /b 0

:python_missing
echo Python 3.10 or later is required.

:failed
echo Campus Space failed to start. See the error above.
pause
exit /b 1
