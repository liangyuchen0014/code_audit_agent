@echo off
setlocal
python "%~dp0manage.py" stop
exit /b %errorlevel%
