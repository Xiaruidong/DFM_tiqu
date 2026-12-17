# 工程图纸信息提取系统 —— 单镜像（nginx + uvicorn）
# 构建上下文必须是仓库根目录：docker build -t dfm-tiqu:latest .
# 原因：backend/services/extraction.py 会读取 ../../docs/image_extraction_schema.json

# 基础镜像/包源可用 --build-arg 覆盖（内网或受限网络下换成内网镜像站）
# node:22-alpine / python:3.12-slim 是测试机 192.168.110.110 上已有的组合（2026-12-07 构建验证）
ARG NODE_IMAGE=node:22-alpine
ARG PYTHON_IMAGE=python:3.12-slim
ARG NPM_REGISTRY=https://registry.npmjs.org
ARG APT_MIRROR=http://deb.debian.org
ARG PIP_INDEX_URL=https://pypi.org/simple

# ---------- 1. 前端构建 ----------
FROM ${NODE_IMAGE} AS frontend
ARG NPM_REGISTRY
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --registry=${NPM_REGISTRY}
COPY frontend/ ./
RUN npm run build

# ---------- 2. 运行镜像 ----------
FROM ${PYTHON_IMAGE}
ARG APT_MIRROR
ARG PIP_INDEX_URL

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai \
    BACKEND_PORT=8000

# poppler-utils：pdf2image 依赖 pdftoppm
# libgl1 / libglib2.0-0：opencv (cv2) 依赖
# libgomp1：paddlepaddle 依赖
RUN if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        sed -i "s|http://deb.debian.org|${APT_MIRROR}|g; s|http://security.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    elif [ -f /etc/apt/sources.list ]; then \
        sed -i "s|http://deb.debian.org|${APT_MIRROR}|g; s|http://security.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list; \
    fi \
    && apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils \
        nginx \
        curl \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/nginx/sites-enabled/default

WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --index-url ${PIP_INDEX_URL} -r requirements.txt

COPY backend/ ./
COPY docs/image_extraction_schema.json /app/docs/image_extraction_schema.json

COPY --from=frontend /build/dist /usr/share/nginx/html
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/entrypoint.sh /usr/local/bin/entrypoint.sh
# Windows 下 core.autocrlf=true 会把脚本检出成 CRLF，shebang 变成 "#!/bin/bash\r" 导致 exec 报 no such file or directory
# 构建时统一去掉 \r，避免宿主机换行符影响容器启动
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh /etc/nginx/conf.d/default.conf \
    && chmod +x /usr/local/bin/entrypoint.sh \
    && mkdir -p uploads history tools_tasks

EXPOSE 80
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
