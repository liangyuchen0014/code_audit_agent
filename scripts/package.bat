@echo off
REM Windows 打包脚本
cd /d %~dp0..
if exist dist rmdir /s /q dist
mkdir dist

REM 拷贝主要文件
copy server.py dist\
xcopy services dist\services /E /I
copy app.js dist\
copy index.html dist\
copy styles.css dist\

REM 可根据需要添加更多文件

echo 打包完成，文件在 dist 目录。
