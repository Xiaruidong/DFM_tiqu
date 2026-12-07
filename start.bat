@echo off
echo ========================================
echo 工程图纸信息提取系统 - 快速启动
echo ========================================
echo.

REM 检查API密钥是否设置
if "%DEEPSEEK_API_KEY%"=="" (
    echo [提示] 未设置DEEPSEEK_API_KEY环境变量
    echo 请在backend/.env文件中设置你的API密钥
    echo 或者使用: set DEEPSEEK_API_KEY=your-api-key
    echo.
    echo 使用演示模式启动...
    set DEEPSEEK_API_KEY=demo-key
) else (
    echo [检测] 已设置DEEPSEEK_API_KEY环境变量
)

echo.
echo [1/3] 启动后端服务...
cd backend
python main.py
if %errorlevel% neq 0 (
    echo 后端启动失败！请检查Python环境和依赖。
    pause
    exit /b 1
)

echo.
echo 后端服务已启动在 http://localhost:8000
echo.
echo [2/3] 启动前端服务...
cd ..\frontend
start cmd /k "npm run dev"

echo.
echo ========================================
echo 系统启动完成！
echo 前端地址: http://localhost:3001
echo 后端地址: http://localhost:8000
echo API文档: http://localhost:8000/docs
echo ========================================
pause
