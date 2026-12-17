"""在测试服务器上构建 DFM_TiQu 镜像（走 Portainer 的 Docker API，不需要服务器 SSH）。

用法（在仓库根目录执行）：
    set PORTAINER_USER=...  &  set PORTAINER_PASSWORD=...
    python deploy/build_remote.py --check          # 只读：登录、看端点、看基础镜像是否存在
    python deploy/build_remote.py --tag 20261207   # 构建 dfm-tiqu:20261207（同时打 latest）

可选参数：
    --url           默认 https://192.168.110.110:9443
    --image         默认 dfm-tiqu
    --build-arg K=V 传给 Dockerfile 的构建参数（NODE_IMAGE / PYTHON_IMAGE / APT_MIRROR / PIP_INDEX_URL / NPM_REGISTRY）
"""
import argparse
import json
import os
import ssl
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CTX = ssl._create_unverified_context()

EXCLUDE_DIRS = {
    ".git", ".idea", ".vscode", "__pycache__", ".venv", "venv",
    "node_modules", "dist", "uploads", "history", "tools_tasks",
}
EXCLUDE_FILES = {".env", "*.tar", "*.tar.gz"}

BASE_IMAGES = ("node:20-alpine", "python:3.11-slim")


def log(msg: str) -> None:
    print(msg, flush=True)


class BuildError(RuntimeError):
    pass


def api(method: str, path: str, body=None, token=None, headers=None,
        timeout: int = 120, raw: bool = False):
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(BASE_URL + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=timeout) as resp:
            payload = resp.read()
            if raw:
                return resp.status, payload
            return resp.status, (json.loads(payload) if payload else None)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def login(user: str, password: str) -> str:
    status, payload = api("POST", "/api/auth", {"Username": user, "Password": password})
    if status != 200 or not isinstance(payload, dict) or "jwt" not in payload:
        raise BuildError(f"Portainer 登录失败：HTTP {status}")
    return payload["jwt"]


def endpoint_id(token: str) -> int:
    status, endpoints = api("GET", "/api/endpoints", token=token)
    if status != 200 or not isinstance(endpoints, list) or not endpoints:
        raise BuildError(f"取 Docker 端点失败：HTTP {status}")
    return int(endpoints[0]["Id"])


def existing_images(token: str, ep: int) -> list[str]:
    status, images = api("GET", f"/api/endpoints/{ep}/docker/images/json", token=token)
    if status != 200 or not isinstance(images, list):
        return []
    tags = []
    for img in images:
        for tag in img.get("RepoTags") or []:
            tags.append(tag)
    return tags


def make_context(root: Path, target: Path) -> int:
    if target.exists():
        target.unlink()
    with tarfile.open(target, "w") as tar:
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            parts = set(rel.parts)
            if parts & EXCLUDE_DIRS:
                continue
            if path.is_file():
                name = path.name
                if name == ".env" or name.endswith((".tar", ".tar.gz", ".pyc")):
                    continue
                if rel.as_posix() == "deploy/.env":
                    continue
            tar.add(path, arcname=rel.as_posix(), recursive=False)
    return target.stat().st_size


def build(ep: int, token: str, context: Path, image_ref: str, extra_tags: list[str],
          build_args: dict[str, str], pull: bool = True) -> None:
    params = [("t", image_ref)] + [("t", t) for t in extra_tags]
    params += [("dockerfile", "Dockerfile"), ("rm", "1"), ("forcerm", "1"),
               ("pull", "1" if pull else "0")]
    if build_args:
        params.append(("buildargs", json.dumps(build_args)))
    query = urllib.parse.urlencode(params)
    log(f"开始构建 {image_ref} ...")
    started = time.time()
    status, payload = api(
        "POST", f"/api/endpoints/{ep}/docker/build?{query}",
        body=context.read_bytes(), token=token,
        headers={"Content-Type": "application/x-tar"},
        timeout=3600, raw=True,
    )
    elapsed = time.time() - started
    text = payload.decode("utf-8", "replace")

    errors = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        for key in ("error", "errorDetail"):
            if obj.get(key):
                errors.append(str(obj[key]))

    tail = text.strip().splitlines()[-25:]
    for line in tail:
        log("  " + line[:300])

    if status != 200 or errors:
        raise BuildError(f"构建失败（HTTP {status}）：{errors[:3]}")
    log(f"构建完成，耗时 {elapsed / 60:.1f} 分钟")


def main() -> int:
    parser = argparse.ArgumentParser(description="在测试服务器构建 DFM_TiQu 镜像")
    parser.add_argument("--url", default=os.environ.get("PORTAINER_URL", "https://192.168.110.110:9443"))
    parser.add_argument("--user", default=os.environ.get("PORTAINER_USER", ""))
    parser.add_argument("--password", default=os.environ.get("PORTAINER_PASSWORD", ""))
    parser.add_argument("--image", default="dfm-tiqu")
    parser.add_argument("--tag", default=time.strftime("%Y%m%d%H%M"))
    parser.add_argument("--build-arg", action="append", default=[], metavar="K=V")
    parser.add_argument("--check", action="store_true", help="只做只读检查，不构建")
    parser.add_argument("--no-pull", action="store_true",
                        help="不强制拉基础镜像（服务器上已有 node:22-alpine / python:3.12-slim 时用）")
    args = parser.parse_args()

    global BASE_URL
    BASE_URL = args.url.rstrip("/")

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    if not args.user or not args.password:
        log("缺少 PORTAINER_USER / PORTAINER_PASSWORD（或 --user/--password）")
        return 2

    token = login(args.user, args.password)
    ep = endpoint_id(token)
    log(f"Portainer      {BASE_URL}")
    log(f"Docker 端点    {ep}")

    tags = existing_images(token, ep)
    for base in BASE_IMAGES:
        log(f"基础镜像       {base}: {'已存在' if base in tags else '服务器上没有'}")

    if args.check:
        log("只读检查完成（未构建）")
        return 0

    build_args = {}
    for item in args.build_arg:
        if "=" not in item:
            log(f"忽略非法 --build-arg：{item}")
            continue
        key, value = item.split("=", 1)
        build_args[key] = value

    root = Path(__file__).resolve().parents[1]
    context = Path(os.environ.get("TEMP", "/tmp")) / "dfm-tiqu-context.tar"
    size = make_context(root, context)
    log(f"构建上下文      {root}（{size / 1024 / 1024:.1f} MB）")

    image_ref = f"{args.image}:{args.tag}"
    build(ep, token, context, image_ref, [f"{args.image}:latest"], build_args, pull=not args.no_pull)
    log(f"镜像已就绪：{image_ref} / {args.image}:latest")
    return 0


if __name__ == "__main__":
    BASE_URL = "https://192.168.110.110:9443"
    try:
        sys.exit(main())
    except BuildError as exc:
        log(f"失败：{exc}")
        sys.exit(1)
