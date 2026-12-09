@echo off
setlocal
set COMFY_DIR=D:\Workplace\ComfyUI
set PY=%COMFY_DIR%\venv\Scripts\python.exe
cd /d "%~dp0"

call :ping
if not errorlevel 1 goto run
echo Starting ComfyUI on your GPU...
start "ComfyUI" /min cmd /c "cd /d %COMFY_DIR% && venv\Scripts\python.exe main.py"
:wait
timeout /t 3 /nobreak >nul
call :ping
if errorlevel 1 goto wait

:run
"%PY%" make_thumbnail.py
start "" "%~dp0out"
pause
exit /b

:ping
powershell -NoProfile -Command "try{Invoke-WebRequest http://127.0.0.1:8188/system_stats -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0}catch{exit 1}"
exit /b %errorlevel%
