@echo off
REM Windows 停止脚本
REM 结束 server.py 进程
for /f "tokens=2 delims==;" %%i in ('wmic process where "CommandLine like '%%server.py%%' and not CommandLine like '%%wmic%%'" get ProcessId /value') do (
    echo Stopping server.py, PID: %%i
    taskkill /PID %%i /F
)
echo Stop script finished.
