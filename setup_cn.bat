@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
::  代码走查智能体 —— 一键环境构建脚本
::  用法:  setup_cn.bat [install|start|build|help]
::    install  仅创建虚拟环境并安装依赖（默认）
::    start    构建完成后直接启动后台服务
::    build    使用 PyInstaller 打包为可执行文件
::    help     显示帮助信息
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

echo [ERROR] 未知模式: %MODE%
goto :help

:: ----------------------------------------------------------
:step_install
echo.
echo [1/3] 检查 uv 工具 ...
where uv >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] 未找到 uv，尝试 pip 安装 ...
    python -m pip install uv --quiet
    if %errorlevel% neq 0 (
        echo [ERROR] uv 安装失败，请手动安装: https://docs.astral.sh/uv/
        exit /b 1
    )
)
echo [OK] uv 就绪

echo.
echo [2/3] 创建/校验虚拟环境 ...
if not exist "%VENV_PYTHON%" (
    uv venv "%VENV%" --python 3.14
    if %errorlevel% neq 0 (
        echo [ERROR] 虚拟环境创建失败
        exit /b 1
    )
    echo [OK] 虚拟环境已创建: %VENV%
) else (
    echo [OK] 虚拟环境已存在，跳过创建
)

echo.
echo [3/3] 安装依赖 (requirements.txt) ...
uv pip install -r "%REQUIREMENTS%" --python "%VENV_PYTHON%"
if %errorlevel% neq 0 (
    echo [ERROR] 依赖安装失败
    exit /b 1
)
echo [OK] 依赖安装完成

if /I "%MODE%"=="install" goto :done
if /I "%MODE%"=="start"   goto :launch
if /I "%MODE%"=="build"   goto :pyinstaller

:: ----------------------------------------------------------
:launch
echo.
echo [启动] 后台启动服务 ...
call "%PROJECT_ROOT%\scripts\start.bat" bg
exit /b %errorlevel%

:: ----------------------------------------------------------
:pyinstaller
echo.
echo [打包] 运行 PyInstaller 打包 ...
"%VENV_PYTHON%" "%PROJECT_ROOT%\build.py"
if %errorlevel% neq 0 (
    echo [ERROR] 打包失败，请查看上方日志
    exit /b 1
)
echo [OK] 打包完成，输出目录: %PROJECT_ROOT%\dist\
goto :done

:: ----------------------------------------------------------
:done
echo.
echo ============================================================
echo  全部完成！
echo  启动服务: setup_cn.bat start
echo  打包程序: setup_cn.bat build
echo ============================================================
exit /b 0

:: ----------------------------------------------------------
:help
echo.
echo 用法: setup_cn.bat [install^|start^|build^|help]
echo.
echo   install  仅创建虚拟环境并安装依赖（默认）
echo   start    构建完成后直接启动后台服务
echo   build    使用 PyInstaller 打包为可执行 Windows 程序
echo   help     显示此帮助信息
echo.
echo 说明:
echo   - 优先使用 uv 管理依赖（速度更快）
echo   - 虚拟环境位于: .venv\
echo   - 服务默认端口: 8000  ( http://127.0.0.1:8000 )
echo.
exit /b 0
