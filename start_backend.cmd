@echo off
rem ============================================================
rem  ACE-Step Studio - start headless inference backend (:8001)
rem  Gradio UI is NOT used. API only.
rem
rem  Uses webui\backend_launch.py, which supplies a default quantization
rem  mode when the caller does not specify one. When ACESTEP_QUANTIZATION
rem  is unset, the default follows this machine's detected VRAM tier
rem  (INT8 on low-VRAM cards, disabled on large ones).
rem ============================================================
setlocal
cd /d "%~dp0"

set "PY=%~dp0env\python.exe"
if not exist "%PY%" (
  echo [ERROR] conda env not found. Run install_env.cmd first.
  pause
  exit /b 1
)

rem Local services must bypass proxy
set "NO_PROXY=127.0.0.1,localhost,::1"
set "no_proxy=127.0.0.1,localhost,::1"

rem Portable ffmpeg (required for mp3/aac/opus export)
if exist "%~dp0tools\ffmpeg\bin\ffmpeg.exe" (
  set "PATH=%~dp0tools\ffmpeg\bin;%PATH%"
)

set "ACESTEP_API_HOST=127.0.0.1"
set "ACESTEP_API_PORT=8001"
set "ACESTEP_QUANTIZATION=int8_weight_only"

echo Starting ACE-Step API on http://%ACESTEP_API_HOST%:%ACESTEP_API_PORT%
echo Models are loaded on the first request (first run may take 1-2 min).
echo.

"%PY%" "%~dp0webui\backend_launch.py" --host %ACESTEP_API_HOST% --port %ACESTEP_API_PORT%
pause
