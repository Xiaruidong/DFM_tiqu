#!/bin/bash
# 单容器内启动 uvicorn(127.0.0.1:8000) + nginx(80)，任一退出则整体退出
set -euo pipefail

cd /app/backend
mkdir -p uploads history tools_tasks

PORT="${BACKEND_PORT:-8000}"

python -m uvicorn main:app \
    --host 127.0.0.1 \
    --port "${PORT}" \
    --workers 1 \
    --timeout-keep-alive 75 &
BACKEND_PID=$!

cleanup() {
    kill -TERM "${BACKEND_PID}" 2>/dev/null || true
    nginx -s quit 2>/dev/null || true
}
trap cleanup TERM INT

nginx -g 'daemon off;' &
NGINX_PID=$!

set +e
wait -n "${BACKEND_PID}" "${NGINX_PID}"
EXIT_CODE=$?
cleanup
exit "${EXIT_CODE}"
