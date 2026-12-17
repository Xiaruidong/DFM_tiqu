# DFM_TiQu 部署说明（测试环境）

## 形态

单镜像、单容器：容器内 `nginx`（对外 80）托管前端静态文件，`uvicorn`（127.0.0.1:8000）跑 FastAPI。
compose 默认对外端口 30002，**测试机实际用 30100**（30002 已被占用）；通过 `/dfm/` 同源反代后端，避免 CORS、跨域上传和 SSE 缓冲问题。

```
浏览器 → :30100 nginx → /           前端 dist
                      → /dfm/api/*   剥前缀 → 127.0.0.1:8000/api/*
                      → /dfm/uploads/*          → 127.0.0.1:8000/uploads/*
```

状态持久化：`/app/backend/uploads`（上传原图、callout 裁剪图）与 `/app/backend/history`（历史任务 JSON）挂匿名卷 `dfm_uploads` / `dfm_history`，不挂卷重启即丢。

## 1. 准备配置

```bash
cd deploy
cp .env.example .env
# 编辑 .env：DEEPSEEK_API_KEY 必填；ENABLE_REAL_AI 必须为 true
```

⚠️ `ENABLE_REAL_AI` 默认为 `false`，此时 `/api/extract` 会直接抛「未启用真实AI提取，请设置ENABLE_REAL_AI=true」（HTTP 200 + 错误体），看起来"秒回"其实是没调用模型。测试环境务必设成 `true`。

## 2. 构建镜像

构建上下文必须是**仓库根目录**（`backend/services/extraction.py` 要读 `../../docs/image_extraction_schema.json`）。

```bash
cd DFM_tiqu
docker build -t dfm-tiqu:latest .
```

拉不到 Docker Hub / Debian 源时用 `--build-arg` 换镜像站或内网源：

```bash
docker build \
  --build-arg NODE_IMAGE=docker.m.daocloud.io/library/node:22-alpine \
  --build-arg PYTHON_IMAGE=docker.m.daocloud.io/library/python:3.12-slim \
  --build-arg APT_MIRROR=https://mirrors.aliyun.com \
  --build-arg PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
  --build-arg NPM_REGISTRY=https://registry.npmmirror.com \
  -t dfm-tiqu:latest .
```

五个 arg 的默认值是 `node:22-alpine` / `python:3.12-slim` / `deb.debian.org` / `pypi.org/simple` / `registry.npmjs.org`，内网构建时按需覆盖即可。

测试机 `192.168.110.110` 没有本机 shell 时的两种方式：

- **推荐（已实测）**：仓库自带 `deploy/build_remote.py`，走 Portainer 的 Docker API 直接在那台机上构建，不需要服务器 SSH：

```bash
set PORTAINER_USER=<Portainer 账号>
set PORTAINER_PASSWORD=<Portainer 密码>
python deploy/build_remote.py --check          # 只读：登录、端点、基础镜像检查
python deploy/build_remote.py --tag 20261207 --no-pull
```

实测（2026-12-07）：上下文 16.3 MB，构建 9.1 分钟成功，产出 `dfm-tiqu:20261207` + `dfm-tiqu:latest`。

⚠️ 那台机**拉不到 Docker Hub**（镜像搜索接口超时），但本地已有 `node:22-alpine` 与 `python:3.12-slim`（Dockerfile 默认值就是这两个），所以必须加 `--no-pull`；apt / pip / npm 出网正常，无需换源。

- 有 SSH：`tar --exclude=.git --exclude=node_modules -czf dfm-tiqu.tar.gz Dockerfile .dockerignore backend frontend docs deploy && scp dfm-tiqu.tar.gz <user>@192.168.110.110:/tmp/`，远端解包后 `docker build -t dfm-tiqu:latest .`

首次构建预计 10–20 分钟，镜像约 2GB+（paddlepaddle / paddleocr 占大头）。

## 3. 起栈（Portainer 或宿主机 compose）

在 `192.168.110.110` 上新建独立栈（**不要并入财宝的 `matdao-caibao` 栈**）：

```bash
cd deploy
docker compose up -d
```

Portainer：Stacks → Add stack → 粘贴 `deploy/docker-compose.yml` 内容，把 `.env` 里的键值填进栈的 **Environment variables**（不要依赖 `env_file`，Portainer 2.33 建栈时不会写 `.env`，会报 `env file /data/compose/<id>/.env not found`），部署后容器名 `dfm-tiqu`。

**端口注意**：`192.168.110.110` 的 `30002` 已被别的进程占用（返回 404 的 Tomcat 风格页面，30005/30007/30010 也被占），实测部署改用 **`30100`**（栈变量 `HOST_PORT=30100`），30100 当时无人监听且可达。

## 4. 验证

```bash
# 容器健康（compose healthcheck 走的就是这条链路）
curl -fsS http://192.168.110.110:30100/dfm/api/health
# 期望：{"status":"healthy","service":"extraction-api"}

# 前端可访问
curl -I http://192.168.110.110:30100/
```

页面手测一条完整链路：`信息提取` → 选 `AI智能提取` → 上传 `示例2-图纸.pdf` → 看到流式进度并出尺寸表；再测一次 `符号级高精度提取` 的两阶段（含裁剪图能否显示，验证 `/dfm/uploads/` 反代）。

## 5. 回滚

```bash
docker compose down
TAG=<上一个可用tag> docker compose up -d
# 或直接切回上一镜像：docker run -p 30100:80 --env-file .env dfm-tiqu:<旧tag>
```

## 已知限制

- **无鉴权**：接口匿名可调（`allow_origins=["*"]`），谁都能消耗 DeepSeek 额度。测试环境建议只在内网暴露，或后续加一层 Basic Auth。
- **依赖未锁版本**：`backend/requirements.txt` 全是 `>=`，重建镜像可能装到新版本。已确认能启动的镜像请保留 tag，勿用 `latest` 直接覆盖。
- **OCR 首次调用慢**：`paddleocr` 首次会下载/加载模型，`OCR优先`/`纯OCR` 策略首请求可能超时；默认的 `llm_only` 不受影响。
- **单 worker**：`uvicorn --workers 1` 是刻意的，进程内有 few-shot 缓存与任务表；扩多副本会丢缓存且 `tools_api` 内存任务表不共享。
- **容器需出网**：要能访问 `https://api.deepseek.com`（或配置 `DEEPSEEK_BASE_URL` 指向内网网关）。
- **前端不要再手工拆 chunk**：`vite.config.ts` 的 `manualChunks` 把 `vue` / `element-plus` 拆开会让生产构建白屏（`ReferenceError: Cannot access '...' before initialization`），已置为 `undefined`，dev 模式看不出来。
- **K8s 端口段**：`192.168.110.110` 的 30000–32767 是 NodePort 段，30002/30005/30007/30010 已被占；用过的端口容易被别的服务抢走，换端口后记得同步改栈变量 `HOST_PORT`。
