#!/bin/bash

echo "========================================"
echo "工程图纸信息提取系统 - 快速启动"
echo "========================================"
echo

# 启动后端服务
echo "[1/3] 启动后端服务..."
cd backend
python main.py &
BACKEND_PID=$!

if [ $? -ne 0 ]; then
    echo "后端启动失败！请检查Python环境和依赖。"
    exit 1
fi

echo "后端服务已启动在 http://localhost:8000"
echo

# 启动前端服务
echo "[2/3] 启动前端服务..."
cd ../frontend
npm run dev &
FRONTEND_PID=$!

echo
echo "========================================"
echo "系统启动完成！"
echo "前端地址: http://localhost:3001"
echo "后端地址: http://localhost:8000"
echo "API文档: http://localhost:8000/docs"
echo "========================================"

# 等待用户输入
echo "按 Ctrl+C 停止服务"
wait

# 清理进程
kill $BACKEND_PID $FRONTEND_PID
