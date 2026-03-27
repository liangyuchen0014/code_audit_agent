@echo off
setlocal
python "%~dp0manage.py" package
exit /b %errorlevel%
