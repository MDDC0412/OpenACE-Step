@echo off
rem ============================================================
rem  ACE-Step Studio - one click environment setup
rem  Creates conda env at .\env and installs headless deps.
rem  NOTE: keep this file pure ASCII (cmd.exe parses as GBK).
rem ============================================================
setlocal
cd /d "%~dp0"

set "CONDA_BAT=D:\MiniConda\minconda\condabin\conda.bat"
if not exist "%CONDA_BAT%" (
  echo [ERROR] conda not found: %CONDA_BAT%
  pause
  exit /b 1
)

if not exist "env\python.exe" (
  echo [1/4] Creating conda env at .\env ...
  call "%CONDA_BAT%" create -p "%~dp0env" python=3.12 -y
  if errorlevel 1 (
    echo [ERROR] conda create failed.
    pause
    exit /b 1
  )
) else (
  echo [1/4] Conda env already exists, skip.
)

set "PY=%~dp0env\python.exe"

echo [2/4] Generating requirements-headless.txt (gradio removed) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$l = Get-Content 'requirements.txt' | Where-Object { $_ -notmatch '^\s*gradio' }; $l | Set-Content -Encoding UTF8 'requirements-headless.txt'"

echo [3/4] Installing Python dependencies (10-20 min) ...
"%PY%" -m pip install --no-input --disable-pip-version-check -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements-headless.txt
if errorlevel 1 (
  echo [ERROR] dependency install failed. Retry with proxy:
  echo   set HTTPS_PROXY=http://127.0.0.1:7890
  pause
  exit /b 1
)

echo [4/4] Installing local nano-vllm package ...
"%PY%" -m pip install --no-input -e "acestep\third_parts\nano-vllm"

echo.
echo Done. Environment: %~dp0env
echo Activate with:  conda activate %~dp0env
pause
