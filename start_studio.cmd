@echo off
rem ============================================================
rem  ACE-Step Studio - start the bridge service (:8187)
rem  Requires the inference backend (:8001) to be running.
rem ============================================================
setlocal
cd /d "%~dp0"

set "PY=%~dp0env\python.exe"
if not exist "%PY%" (
  echo [ERROR] conda env not found. Run install_env.cmd first.
  pause
  exit /b 1
)

set "NO_PROXY=127.0.0.1,localhost,::1"
set "no_proxy=127.0.0.1,localhost,::1"

echo Starting bridge on http://127.0.0.1:8187
echo Health check: http://127.0.0.1:8187/api/health
echo.

"%PY%" -m webui.server
pause
