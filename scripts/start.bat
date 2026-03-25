@echo off
setlocal EnableExtensions EnableDelayedExpansion

set "MODE=%~1"
if "%MODE%"=="" set "MODE=bg"

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..") do set "PROJECT_ROOT=%%~fI"
set "PYTHON_EXE=%PROJECT_ROOT%\.venv\Scripts\python.exe"
set "SERVER_SCRIPT=%PROJECT_ROOT%\server.py"
set "APP_URL=http://127.0.0.1:8000"
set "HEALTH_URL=http://127.0.0.1:8000/api/health"
set "PORT=8000"

if not exist "%PYTHON_EXE%" (
    echo [ERROR] Python not found: "%PYTHON_EXE%"
    exit /b 1
)

if /I "%MODE%"=="help" goto :help
if /I "%MODE%"=="status" goto :status
if /I "%MODE%"=="stop" goto :stop
if /I "%MODE%"=="fg" goto :fg
if /I "%MODE%"=="bg" goto :bg

echo [ERROR] Unknown mode: %MODE%
goto :help

:bg
call :find_pid
if defined RUNNING_PID (
    echo [INFO] Port %PORT% is already in use. PID: %RUNNING_PID%
    echo [INFO] Open %APP_URL%
    exit /b 0
)
echo [INFO] Starting in background...
start "CodeReviewAgent Server" /D "%PROJECT_ROOT%" "%PYTHON_EXE%" "%SERVER_SCRIPT%"
call :wait_health
if %errorlevel% equ 0 (
    call :find_pid
    echo [OK] Server started. PID: %RUNNING_PID%. URL: %APP_URL%
    exit /b 0
)
echo [WARN] Process started, but URL is not ready yet: %APP_URL%
echo [HINT] Run "scripts\start.bat status" after a few seconds.
exit /b 2

:fg
call :find_pid
if defined RUNNING_PID (
    echo [INFO] Port %PORT% is already in use. PID: %RUNNING_PID%
    echo [INFO] Use "scripts\start.bat stop" first if you want foreground mode.
    exit /b 0
)
echo [INFO] Starting in foreground...
cd /d "%PROJECT_ROOT%"
"%PYTHON_EXE%" "%SERVER_SCRIPT%"
exit /b %errorlevel%

:stop
call :find_pid
if not defined RUNNING_PID (
    echo [INFO] No process is listening on port %PORT%.
    exit /b 0
)
taskkill /PID %RUNNING_PID% /F >nul 2>&1
timeout /t 1 /nobreak >nul
call :find_pid
if defined RUNNING_PID (
    echo [WARN] Failed to stop PID %RUNNING_PID%.
    exit /b 1
)
echo [OK] Server stopped.
exit /b 0

:status
call :find_pid
if not defined RUNNING_PID (
    echo [INFO] Not running. No listener on port %PORT%.
    exit /b 1
)
call :check_health
if !errorlevel! equ 0 (
    echo [OK] Running. PID: %RUNNING_PID%. URL ready: %APP_URL%
    exit /b 0
)
echo [WARN] Port %PORT% is listening with PID %RUNNING_PID%, but URL is not ready: %APP_URL%
exit /b 2

:find_pid
set "RUNNING_PID="
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort %PORT% -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess)"`) do (
    if not "%%P"=="" set "RUNNING_PID=%%P"
)
exit /b 0

:check_health
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 3; if ($r.StatusCode -eq 200) { exit 0 } else { exit 2 } } catch { exit 1 }"
exit /b %errorlevel%

:wait_health
for /L %%I in (1,1,10) do (
    call :check_health
    if !errorlevel! equ 0 exit /b 0
    timeout /t 1 /nobreak >nul
)
exit /b 1

:help
echo Usage: scripts\start.bat [bg^|fg^|stop^|status^|help]
echo   bg      Start server in background ^(default^)
echo   fg      Start server in foreground
echo   stop    Stop process on port 8000
echo   status  Show running status and URL health
exit /b 0
