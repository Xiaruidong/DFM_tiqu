#!/bin/bash
# 重启后台服务脚本

echo "正在停止现有的后台服务..."
# 查找并停止现有的uvicorn进程
pkill -f "uvicorn.*main:app" || echo "没有找到运行中的后台服务"

# 等待进程完全停止
sleep 2

echo "正在启动新的后台服务..."
cd "d:/vue_project/DFM_TiQu/backend"

# 启动后台服务，并将输出重定向到日志文件
nohup python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload > backend_output.log 2>&1 &

echo "后台服务已重启"
echo "日志文件: d:/vue_project/DFM_TiQu/backend/backend_output.log"
echo "服务地址: http://localhost:8000"
echo ""
echo "查看实时日志命令:"
echo "  tail -f d:/vue_project/DFM_TiQu/backend/backend_output.log"
