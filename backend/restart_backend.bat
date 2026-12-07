@echo off
REM 重启后台服务脚本 (Windows版本)

echo 正在停止现有的后台服务...
taskkill /F /IM python.exe /FI "WINDOWTITLE eq uvicorn*" 2>NUL
timeout /t 2 /nobreak >NUL

echo 正在启动新的后台服务...
cd /d d:\vue_project\DFM_TiQu\backend

REM 启动后台服务，并将输出重定向到日志文件
start "Backend Service" cmd /k "python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload > backend_output.log 2>&1"

echo 后台服务已重启
echo 日志文件: d:\vue_project\DFM_TiQu\backend\backend_output.log
echo 服务地址: http://localhost:8000
echo.
echo 查看日志文件: backend_output.log
echo.
pause
