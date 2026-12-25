@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
  echo TRX Screen needs Python 3.10 or newer.
  echo Get it from https://www.python.org/downloads/ and run this file again,
  echo or use the installer, which needs nothing else:
  echo https://github.com/Vaeli0s/trx-screen/releases/latest
  pause
  exit /b 1
)
echo Setting up, this takes about a minute.
if not exist .venv\Scripts\python.exe %PY% -m venv .venv || goto failed
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt || goto failed
.venv\Scripts\python.exe tools\setup.py %* || goto failed
exit /b 0

:failed
echo.
echo Something went wrong. The lines above say what.
pause
exit /b 1
