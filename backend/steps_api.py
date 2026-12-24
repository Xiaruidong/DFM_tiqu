# -*- coding: utf-8 -*-
"""分步原子接口 /tools/steps/*

把工程图纸提取流程拆成可独立调用的步骤，供智能体平台（Agent）按需编排：
  1. upload      上传图纸，换 file_key
  2. detect      阶段1：符号检测 + 圈号识别 + 模式判别（callout/direct）
  3. confirm     保存核对结果（人工或智能体校验后的行）
  4. reread      单符号调整裁剪框重读
  5. dimensions  阶段2：尺寸精读（整图解读 + few-shot + 自适应窗口）
  6. full_extract 完整提取（材料/镀层/磁性能/技术要求等）
  7. state       查询任务状态（state.json）
  8. schema      步骤自描述（参数与返回结构）

长耗时步骤（detect/dimensions/full_extract/reread）支持异步模式：传 async_run=true
立即返回 job_id，用 GET /tools/steps/job/{job_id} 轮询结果。
"""
import json
import os
import time
import traceback
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

STEPS_DIR = Path("uploads") / "steps"
STEPS_DIR.mkdir(parents=True, exist_ok=True)

# 异步作业表（内存级；进程内可查，重启即失效——结果本身都在 state.json/历史里）
_jobs: dict = {}
_jobs_lock = __import__("threading").Lock()

SCHEMA = {
    "service": "工程图纸信息提取·分步接口",
    "version": "1.0",
    "workflow": [
        {"step": 1, "name": "upload", "endpoint": "POST /tools/steps/upload",
         "input": "multipart文件（图片/PDF，≤50MB）",
         "output": "{file_key}",
         "说明": "上传图纸拿到 file_key，后续步骤凭 file_key/task_id 复用，无需重复传文件"},
        {"step": 2, "name": "detect", "endpoint": "POST /tools/steps/detect",
         "input": "{file_key 或 直接传文件, async_run?}",
         "output": "{task_id, mode, rows[], annotated_image, crops}",
         "说明": "阶段1：OpenCV检测带圈符号→大模型读圈号→模式判别。"
                 "mode=callout(带圈序号图纸)/direct(无序号直接标注)。rows含圈号/置信度/裁剪图，供校验"},
        {"step": 3, "name": "confirm", "endpoint": "POST /tools/steps/confirm",
         "input": "{source_file, rows[]}",
         "output": "{history_id, saved_count}",
         "说明": "保存校验后的符号级结果到历史（strategy=callout_confirm），可被后续提取合入"},
        {"step": 4, "name": "reread", "endpoint": "POST /tools/steps/reread",
         "input": "{task_id, page, x, y, w, h, digit?, seq?, async_run?}",
         "output": "{raw, dims, desc}（3路投票）",
         "说明": "对识别可疑的单符号，按指定裁剪框（PDF pt坐标）重读"},
        {"step": 5, "name": "dimensions", "endpoint": "POST /tools/steps/dimensions",
         "input": "{task_id, symbols[]?, added_points[]?, async_run?}",
         "output": "{rows[]: 序号/尺寸/公差/类型/描述/证据图}",
         "说明": "阶段2：整图解读→few-shot尺寸精读→自适应大窗口重读→文字兜底→粗糙度"},
        {"step": 6, "name": "full_extract", "endpoint": "POST /tools/steps/full_extract",
         "input": "{file_key 或 直接传文件, async_run?}",
         "output": "{dimensions, material_coating, magnetic, technical_requirements[]}",
         "说明": "完整信息提取（技术要求/材料镀层/磁性能等）。建议在 dimensions 之后调用，"
                 "核对过的尺寸会随 confirmed_dims 合入"},
        {"step": 7, "name": "state", "endpoint": "GET /tools/steps/state?task_id=",
         "output": "state.json 内容", "说明": "查询阶段1/2落盘状态"},
        {"step": 8, "name": "history_list", "endpoint": "GET /tools/steps/history",
         "input": "?strategy=&limit=&filename=", "output": "[{id, filename, strategy, created_at, summary}]",
         "说明": "查历史任务清单（按时间倒序，含摘要）。strategy可过滤："
                 "callout_confirm=符号级核对 / llm_only=完整提取 等"},
        {"step": 9, "name": "history_detail", "endpoint": "GET /tools/steps/history/{history_id}",
         "output": "{id, filename, strategy, created_at, extracted_data{...完整结果}}",
         "说明": "查单个历史任务完整详情（尺寸/材料/技术要求等）"},
        {"step": 10, "name": "job", "endpoint": "GET /tools/steps/job/{job_id}",
         "output": "{status: running|done|failed, result|error}",
         "说明": "轮询异步作业结果"},
    ],
    "typical_flow": "upload → detect(异步) → [人工/智能体校验 rows，错的可 reread] → confirm → "
                    "dimensions(异步) → full_extract(异步)；历史结果用 history_list/history_detail 回查",
}


def register_steps(app: FastAPI, extraction_service, callout_service, phased_service):
    """把 /tools/steps/* 端点注册到FastAPI应用"""

    # ---------- 内部工具 ----------
    def _save_upload(content: bytes, filename: str) -> str:
        ext = os.path.splitext(filename)[1] or ".pdf"
        file_key = f"step_{int(time.time())}_{uuid.uuid4().hex[:6]}{ext}"
        path = STEPS_DIR / file_key
        path.write_bytes(content)
        return file_key

    def _path_of(file_key: str) -> str:
        p = STEPS_DIR / file_key
        if not p.exists():
            raise HTTPException(404, f"file_key不存在或已过期: {file_key}")
        return str(p)

    def _submit(job_id: str, fn, *args):
        """把长耗时函数丢进作业表执行"""
        def runner():
            try:
                with _jobs_lock:
                    _jobs[job_id]["status"] = "running"
                result = fn(*args)
                with _jobs_lock:
                    _jobs[job_id].update({"status": "done", "finished_at": time.time(), "result": result})
            except Exception as e:
                traceback.print_exc()
                with _jobs_lock:
                    _jobs[job_id].update({"status": "failed", "error": str(e), "finished_at": time.time()})
        import threading
        with _jobs_lock:
            _jobs[job_id] = {"status": "queued", "created_at": time.time()}
        threading.Thread(target=runner, daemon=True).start()

    async def _run(fn, *args, async_run: bool = False, label: str = ""):
        """统一执行入口：同步等待 或 异步返回job_id"""
        if not async_run:
            return {"async": False, "data": await run_in_threadpool(fn, *args)}
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        _submit(job_id, fn, *args)
        return {"async": True, "job_id": job_id, "job_url": f"/tools/steps/job/{job_id}",
                "label": label, "hint": "GET轮询job_url，status=done后取result"}

    # ---------- 1. schema ----------
    @app.get("/tools/steps/schema")
    async def steps_schema():
        return SCHEMA

    # ---------- 2. upload ----------
    @app.post("/tools/steps/upload")
    async def steps_upload(file: UploadFile = File(...)):
        content_type = (file.content_type or "").lower()
        if not (content_type.startswith("image/") or content_type == "application/pdf"):
            raise HTTPException(400, "只支持图片和PDF文件")
        content = await file.read()
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(400, "文件过大，最大50MB")
        file_key = _save_upload(content, file.filename)
        return {"file_key": file_key, "filename": file.filename, "size": len(content)}

    # ---------- 3. detect（阶段1） ----------
    @app.post("/tools/steps/detect")
    async def steps_detect(
        file: Optional[UploadFile] = File(None),
        file_key: Optional[str] = Form(None),
        async_run: Optional[str] = Form(None),
    ):
        if not file and not file_key:
            raise HTTPException(400, "需要传文件或file_key")
        if file:
            content = await file.read()
            if len(content) > 50 * 1024 * 1024:
                raise HTTPException(400, "文件过大，最大50MB")
            file_key = _save_upload(content, file.filename or "upload.pdf")
        path = _path_of(file_key)
        return await _run(phased_service.phase1, path,
                          async_run=(async_run or "").lower() in ("1", "true", "yes"),
                          label=f"detect:{file_key}")

    # ---------- 4. confirm ----------
    @app.post("/tools/steps/confirm")
    async def steps_confirm(payload: dict):
        from services.history_store import save_history
        rows = payload.get("rows") or []
        if not rows:
            raise HTTPException(400, "没有可保存的行")
        result = {
            "dimensions": {"table_headers": ["序号", "尺寸", "上公差", "下公差"], "rows": rows},
            "metadata": {"document_type": "符号级核对结果", "confirmed_count": len(rows)},
        }
        history_id = save_history(payload.get("source_file") or "未命名", result, strategy="callout_confirm")
        return {"history_id": history_id, "saved_count": len(rows)}

    # ---------- 5. reread ----------
    @app.post("/tools/steps/reread")
    async def steps_reread(payload: dict):
        task_id = payload.get("task_id")
        if not task_id:
            raise HTTPException(400, "缺少task_id")
        try:
            fn = lambda: phased_service.reread(
                task_id, int(payload.get("page", 0)),
                float(payload.get("x", 0)), float(payload.get("y", 0)),
                float(payload.get("w", 0)), float(payload.get("h", 0)),
                payload.get("digit"), payload.get("seq"))
            return await _run(fn, async_run=str(payload.get("async_run", "")).lower() in ("1", "true", "yes"),
                              label=f"reread:{task_id}")
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))

    # ---------- 6. dimensions（阶段2） ----------
    @app.post("/tools/steps/dimensions")
    async def steps_dimensions(payload: dict):
        task_id = payload.get("task_id")
        if not task_id:
            raise HTTPException(400, "缺少task_id（先调detect拿到）")
        symbols_in = payload.get("symbols") or []
        added_points = payload.get("added_points") or []
        fn = lambda: phased_service.phase2(task_id, symbols_in, added_points)
        return await _run(fn, async_run=str(payload.get("async_run", "")).lower() in ("1", "true", "yes"),
                          label=f"dimensions:{task_id}")

    # ---------- 7. full_extract ----------
    @app.post("/tools/steps/full_extract")
    async def steps_full_extract(payload: dict):
        file_key = payload.get("file_key")
        if not file_key:
            raise HTTPException(400, "缺少file_key（先调upload）")
        path = _path_of(file_key)
        confirmed = payload.get("confirmed_dims") or []
        if isinstance(confirmed, (list, dict)):
            confirmed = json.dumps(confirmed, ensure_ascii=False)
        fn = lambda: extraction_service.extract_stream(path, lambda *a: None, "llm_only",
                                                       confirmed_dims=confirmed)
        return await _run(fn, async_run=str(payload.get("async_run", "")).lower() in ("1", "true", "yes"),
                          label=f"full:{file_key}")

    # ---------- 8. state ----------
    @app.get("/tools/steps/state")
    async def steps_state(task_id: str):
        state_path = Path("uploads") / "callouts" / task_id / "state.json"
        if not state_path.exists():
            raise HTTPException(404, f"task_id不存在: {task_id}")
        return json.loads(state_path.read_text(encoding="utf-8"))

    # ---------- 9. 历史任务清单 ----------
    @app.get("/tools/steps/history")
    async def steps_history_list(strategy: Optional[str] = None, filename: Optional[str] = None,
                                 limit: int = 50):
        from services.history_store import list_history
        records = list_history()
        if strategy:
            records = [r for r in records if r.get("strategy") == strategy]
        if filename:
            records = [r for r in records if filename.lower() in (r.get("filename") or "").lower()]
        return {"count": len(records[:limit]), "records": records[:limit]}

    # ---------- 10. 历史任务详情 ----------
    @app.get("/tools/steps/history/{history_id}")
    async def steps_history_detail(history_id: str):
        from services.history_store import get_history
        detail = get_history(history_id)
        if not detail:
            raise HTTPException(404, f"历史任务不存在: {history_id}")
        return detail

    # ---------- 9. job ----------
    @app.get("/tools/steps/job/{job_id}")
    async def steps_job(job_id: str):
        with _jobs_lock:
            job = _jobs.get(job_id)
        if not job:
            raise HTTPException(404, f"job不存在（可能后端已重启）: {job_id}")
        out = dict(job)
        if "result" in out and isinstance(out["result"], dict):
            out["result_size"] = len(json.dumps(out["result"], ensure_ascii=False))
        return out
