@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
::  Code Review Agent - One-click environment setup script
::  Usage: setup.bat [install|start|build|help]
::    install  Create virtual environment and install deps (default)
::    start    Install deps then start service in background
::    build    Package executable with PyInstaller
::    help     Show help message
:: ============================================================

set "MODE=%~1"
if "%MODE%"=="" set "MODE=install"

set "PROJECT_ROOT=%~dp0"
set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
set "VENV=%PROJECT_ROOT%\.venv"
set "VENV_PYTHON=%VENV%\Scripts\python.exe"
set "REQUIREMENTS=%PROJECT_ROOT%\requirements.txt"

if /I "%MODE%"=="help"    goto :help
if /I "%MODE%"=="install" goto :step_install
if /I "%MODE%"=="start"   goto :step_install
if /I "%MODE%"=="build"   goto :step_install

echo [ERROR] Unknown mode: %MODE%
goto :help

:: ----------------------------------------------------------
:step_install
echo.
echo [1/3] Checking uv tool ...
where uv >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] uv not found, trying pip install ...
    python -m pip install uv --quiet
    if %errorlevel% neq 0 (
        echo [ERROR] uv install failed. Install manually: https://docs.astral.sh/uv/
        exit /b 1
    )
)
echo [OK] uv is ready

echo.
echo [2/3] Creating/checking virtual environment ...
if not exist "%VENV_PYTHON%" (
    uv venv "%VENV%" --python 3.14
    if %errorlevel% neq 0 (
        echo [ERROR] Virtual environment creation failed
        exit /b 1
    )
    echo [OK] Virtual environment created: %VENV%
) else (
    echo [OK] Virtual environment exists, skip creation
)

echo.
echo [3/3] Installing dependencies (requirements.txt) ...
uv pip install -r "%REQUIREMENTS%" --python "%VENV_PYTHON%"
if %errorlevel% neq 0 (
    echo [ERROR] Dependency installation failed
    exit /b 1
)
echo [OK] Dependencies installed

if /I "%MODE%"=="install" goto :done
if /I "%MODE%"=="start"   goto :launch
if /I "%MODE%"=="build"   goto :pyinstaller

:: ----------------------------------------------------------
:launch
echo.
echo [START] Launching service in background ...
call "%PROJECT_ROOT%\scripts\start.bat" bg
exit /b %errorlevel%

:: ----------------------------------------------------------
:pyinstaller
echo.
echo [BUILD] Running PyInstaller ...
"%VENV_PYTHON%" "%PROJECT_ROOT%\build.py"
if %errorlevel% neq 0 (
    echo [ERROR] Build failed, check logs above
    exit /b 1
)
echo [OK] Build finished, output: %PROJECT_ROOT%\dist\
goto :done

:: ----------------------------------------------------------
:done
echo.
echo ============================================================
echo  All done!
echo  Start service: setup.bat start
echo  Build package: setup.bat build
echo ============================================================
exit /b 0

:: ----------------------------------------------------------
:help
echo.
echo Usage: setup.bat [install^|start^|build^|help]
echo.
echo   install  Create virtual environment and install deps (default)
echo   start    Install deps then start service in background
echo   build    Package executable for Windows with PyInstaller
echo   help     Show this help
echo.
echo Notes:
echo   - Uses uv for dependency management when available
echo   - Virtual environment path: .venv\
echo   - Default service port: 8000  ( http://127.0.0.1:8000 )
echo.
exit /b 0
