@echo off
setlocal

set "MODE=%~1"
if "%MODE%"=="" set "MODE=bg"

if /I "%MODE%"=="status" (
    python "%~dp0manage.py" status
    exit /b %errorlevel%
)

if /I "%MODE%"=="stop" (
    python "%~dp0manage.py" stop
    exit /b %errorlevel%
)

if /I "%MODE%"=="help" (
    python "%~dp0manage.py" start --help
    exit /b %errorlevel%
)

python "%~dp0manage.py" start %MODE%
exit /b %errorlevel%
