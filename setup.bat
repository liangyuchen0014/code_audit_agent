@echo off
setlocal

set "MODE=%~1"
if "%MODE%"=="" set "MODE=install"

python "%~dp0scripts\manage.py" setup %MODE%
exit /b %errorlevel%
