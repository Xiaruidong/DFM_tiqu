"""智能体工具化 API（/tools/*）：
- POST /tools/execute   提交提取任务（multipart文件 或 file_path），返回task_id
- GET  /tools/result    轮询任务结果（done/running/failed）
- GET  /tools/schema    工具自描述（参数Schema+测试用例说明），供调度平台自动接入

设计要点：
- 长任务异步化：智能体提交后立即拿 task_id，轮询取结果，不会挂死会话
- 结果带 low_confidence 标记与裁剪图URL：智能体可决策"转人工确认"而非硬吞不确定数据
- 复用现有服务与md5缓存：同文件重复调用零模型开销
"""
import os
import json
import time
import uuid
import threading
import traceback
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from typing import Optional

UPLOAD_DIR = Path("uploads")
CALLOUT_TASKS_DIR = Path("tools_tasks")
CALLOUT_TASKS_DIR.mkdir(exist_ok=True)

# 内存任务表（同时落盘便于排查）：task_id -> {status, result, error, created_at, tool, mode}
_tasks: dict = {}
_tasks_lock = threading.Lock()


def register_tools(app: FastAPI, extraction_service, callout_service):
    """把 /tools/* 端点注册到FastAPI应用"""

    def _run_task(task_id: str, tool: str, file_path: str, mode: str):
        try:
            if tool == "extract_drawing":
                if mode == "callout":
                    cached = callout_service.find_cached(file_path)
                    if cached:
                        cached["cached"] = True
                        result = cached
                    else:
                        result = callout_service.extract_stream(file_path, lambda e, d: None)
                    data = _normalize_callout(result)
                else:  # full
                    result = extraction_service.extract_stream(file_path, lambda *a: None, "llm_only")
                    data = _normalize_full(result)
            else:
                raise ValueError(f"未知工具: {tool}")
            with _tasks_lock:
                _tasks[task_id].update({"status": "done", "finished_at": time.time(), "result": data})
        except Exception as e:
            traceback.print_exc()
            with _tasks_lock:
                _tasks[task_id].update({"status": "failed", "error": str(e), "finished_at": time.time()})
        finally:
            # 落盘一份供排查
            try:
                with open(CALLOUT_TASKS_DIR / f"{task_id}.json", "w", encoding="utf-8") as f:
                    json.dump(_tasks.get(task_id, {}), f, ensure_ascii=False, indent=1)
            except Exception:
                pass

    @app.post("/tools/execute")
    async def tools_execute(
        file: Optional[UploadFile] = File(None),
        file_path: Optional[str] = Form(None),
        tool: str = Form("extract_drawing"),
        mode: str = Form("callout"),
        wait: Optional[str] = Form(None),
    ):
        # form里的wait字符串统一转bool（"true"/"1"/"yes"）
        wait = str(wait).lower() in ("true", "1", "yes", "on")
        """提交图纸提取任务。
        - 文件二选一：multipart的file，或服务器本地file_path
        - tool: extract_drawing；mode: callout(符号级,快,含低置信标记) / full(完整信息提取)
        - wait=false 立即返回task_id轮询；wait=true 同步等待(最长10分钟)
        """
        if tool != "extract_drawing":
            raise HTTPException(400, "tool 只支持 extract_drawing")
        if mode not in ("callout", "full"):
            raise HTTPException(400, "mode 只支持 callout / full")

        src_path = None
        if file is not None:
            content = await file.read()
            if len(content) > 50 * 1024 * 1024:
                raise HTTPException(400, "文件过大，最大50MB")
            ext = os.path.splitext(file.filename or "")[1] or ".pdf"
            src_path = str(UPLOAD_DIR / f"tools_{int(time.time())}_{uuid.uuid4().hex[:6]}{ext}")
            with open(src_path, "wb") as f:
                f.write(content)
        elif file_path:
            if not os.path.exists(file_path):
                raise HTTPException(400, f"file_path 不存在: {file_path}")
            src_path = file_path
        else:
            raise HTTPException(400, "必须提供 file(multipart) 或 file_path")

        task_id = f"t{int(time.time()*1000)}_{uuid.uuid4().hex[:6]}"
        with _tasks_lock:
            _tasks[task_id] = {"status": "running", "tool": tool, "mode": mode,
                               "created_at": time.time(), "source": os.path.basename(src_path)}
        threading.Thread(target=_run_task, args=(task_id, tool, src_path, mode), daemon=True).start()

        if wait:
            deadline = time.time() + 600
            while time.time() < deadline:
                with _tasks_lock:
                    st = dict(_tasks[task_id])
                if st["status"] != "running":
                    st["task_id"] = task_id
                    return st
                time.sleep(2)
            return {"task_id": task_id, "status": "running",
                    "hint": "超过10分钟仍在运行，请改用 GET /tools/result 轮询"}
        return {"task_id": task_id, "status": "running",
                "poll": f"GET /tools/result?task_id={task_id}"}

    @app.get("/tools/result")
    async def tools_result(task_id: str):
        """轮询任务结果。status: running / done / failed"""
        with _tasks_lock:
            task = _tasks.get(task_id)
        if not task:
            raise HTTPException(404, f"任务不存在: {task_id}（服务重启后内存任务丢失，请重新提交）")
        out = {"task_id": task_id, **{k: v for k, v in task.items() if k != "source"}}
        if task["status"] == "running":
            out["elapsed_seconds"] = round(time.time() - task["created_at"], 1)
        return out

    @app.get("/tools/schema")
    async def tools_schema():
        """工具自描述：调度平台据此自动生成调用配置"""
        return {
            "tools": [{
                "name": "extract_drawing",
                "description": "工程图纸信息提取：识别带圈序号尺寸/公差/材料/镀层/磁性能/技术要求，输出结构化JSON。callout模式快（约2-5分钟，首次）且带低置信标记；同文件重复调用命中缓存秒回。full模式额外提取材料镀层与技术要求。",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "file": {"type": "string", "description": "图纸文件（multipart上传）或服务器本地路径(file_path字段)，PDF/PNG/JPG"},
                        "mode": {"type": "string", "enum": ["callout", "full"], "default": "callout"},
                    },
                    "required": ["file"],
                },
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string", "enum": ["running", "done", "failed"]},
                        "result": {
                            "type": "object",
                            "properties": {
                                "dimensions": {"type": "array", "description": "尺寸行：序号/数值/单位/类型(含平面度/平行度/surface_roughness)/上下公差/关键尺寸/标注原文"},
                                "materials": {"type": "object", "description": "材料与镀层（full模式）"},
                                "requirements": {"type": "array", "description": "技术要求（full模式）"},
                                "low_confidence_rows": {"type": "array", "description": "低置信行序号，建议转人工核对"},
                                "crops": {"type": "array", "description": "每行证据裁剪图URL，可展示给人工核对"},
                                "cached": {"type": "boolean"},
                            },
                        },
                    },
                },
                "endpoints": {
                    "submit": "POST /tools/execute (multipart: file, tool, mode, wait)",
                    "poll": "GET /tools/result?task_id=...",
                    "schema": "GET /tools/schema",
                },
                "test_cases": [{
                    "name": "示例4-图纸.pdf",
                    "expect": "13行尺寸：1.100±0.02 / VD I / 2.060 +0.04 -0.02 / 0.600 +0.03 -0.01 / 0.830±0.02 / 0.146±0.02 / 0.827±0.02 / 0.500 / 1.500 / 平面度0.03×2 / 平行度0.03 / 1.1±0.02；材料N54SH；镀层Ni-Cu-Ni 10-20μm",
                }],
            }]
        }


def _normalize_callout(result: dict) -> dict:
    rows = result.get("rows", [])
    dims = []
    low = []
    crops = []
    base = os.getenv("PUBLIC_BASE_URL", "")  # 平台有公网域名时配置，裁剪图返回绝对URL
    for r in rows:
        dims.append({
            "序号": r.get("序号"),
            "value": r.get("尺寸标准", {}).get("value"),
            "unit": r.get("尺寸标准", {}).get("unit"),
            "type": r.get("尺寸标准", {}).get("type"),
            "upper_tolerance": r.get("上公差"),
            "lower_tolerance": r.get("下公差"),
            "is_critical": r.get("is_critical"),
            "raw": r.get("标注原文"),
            "low_confidence": r.get("low_confidence"),
        })
        if r.get("low_confidence"):
            low.append(r.get("序号"))
        crops.append({
            "序号": r.get("序号"),
            "symbol_crop": base + r.get("symbol_crop", ""),
            "dim_crop": base + r.get("dim_crop", ""),
        })
    return {
        "dimensions": dims,
        "low_confidence_rows": low,
        "crops": crops,
        "annotated_images": [base + u for u in result.get("annotated_images", [])],
        "stats": result.get("stats"),
        "cached": bool(result.get("cached")),
        "elapsed_seconds": result.get("elapsed_seconds"),
    }


def _normalize_full(result: dict) -> dict:
    ed = result.get("extracted_data", result)
    dims_raw = (ed.get("dimensions") or {}).get("rows", [])
    dims = [{
        "序号": r.get("序号"),
        "value": r.get("尺寸标准", {}).get("value"),
        "unit": r.get("尺寸标准", {}).get("unit"),
        "type": r.get("尺寸标准", {}).get("type"),
        "upper_tolerance": r.get("上公差"),
        "lower_tolerance": r.get("下公差"),
        "is_critical": r.get("is_critical"),
    } for r in dims_raw]
    return {
        "dimensions": dims,
        "materials": ed.get("material_coating"),
        "requirements": ed.get("technical_requirements"),
        "drawing_info": ed.get("drawing_info"),
    }
