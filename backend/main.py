"""
FastAPI服务入口
提供图片信息提取的REST API
"""
import sys
import io

# 设置标准输出为UTF-8编码
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import json
import shutil
from pathlib import Path
import os
from dotenv import load_dotenv
from typing import Optional

# 加载环境变量
load_dotenv()

from services.extraction import ExtractionService
from schemas.extraction_schema import ExtractionResult
from services.history_store import save_history, list_history, get_history, delete_history

app = FastAPI(
    title="图片信息提取API",
    description="基于DeepSeek V4的工程图纸信息提取服务"
)

# CORS配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化服务
extraction_service = ExtractionService()

# 符号级高精度提取：结果裁剪图/标注图静态服务 + 服务实例
from fastapi.staticfiles import StaticFiles
from services.callout_extraction import CalloutExtractionService, CALLOUT_DIR
os.makedirs(CALLOUT_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
callout_service = CalloutExtractionService()

# 智能体工具化API（/tools/*）
from tools_api import register_tools
register_tools(app, extraction_service, callout_service)

# 两阶段符号级提取（圈号识别后插人工校验）
from callouts_phased import PhasedCalloutService
phased_service = PhasedCalloutService(callout_service)

# 分步原子接口（供智能体平台编排）
from steps_api import register_steps
register_steps(app, extraction_service, callout_service, phased_service)


@app.post("/api/callouts/phase1")
async def callouts_phase1(file: UploadFile = File(...)):
    """阶段1：检测符号+识别圈号，返回候选列表等人工校验（删错/改号/补漏）"""
    import time as _t, shutil as _sh
    content_type = (file.content_type or "").lower()
    if not (content_type.startswith("image/") or content_type == "application/pdf"):
        raise HTTPException(400, "只支持图片和PDF文件")
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(400, "文件过大，最大50MB")
    ext = os.path.splitext(file.filename)[1] or ".pdf"
    tmp = UPLOAD_DIR / f"phase1_{int(_t.time())}{ext}"
    with tmp.open("wb") as f:
        f.write(content)
    try:
        t0 = _t.time()
        from starlette.concurrency import run_in_threadpool
        result = await run_in_threadpool(phased_service.phase1, str(tmp))
        result["elapsed_seconds"] = round(_t.time() - t0, 1)
        result["source_file"] = file.filename
        return result
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(500, f"阶段1失败: {e}")
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


@app.post("/api/callouts/phase2")
async def callouts_phase2(payload: dict):
    """阶段2：按人工确认的符号做尺寸精读。
    body: {task_id, symbols: [{idx, digit?}], added_points: [{page, x, y, digit?}]}（坐标为PDF页面pt）"""
    task_id = payload.get("task_id")
    if not task_id:
        raise HTTPException(400, "缺少task_id")
    symbols_in = payload.get("symbols") or []
    added = payload.get("added_points") or []
    if not symbols_in and not added:
        raise HTTPException(400, "symbols与added_points不能同时为空")
    try:
        from starlette.concurrency import run_in_threadpool
        result = await run_in_threadpool(phased_service.phase2, task_id, symbols_in, added)
        result["source_file"] = payload.get("source_file", "")
        return result
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(500, f"阶段2失败: {e}")

# 临时文件目录
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


@app.post("/api/extract-callouts-stream")
async def extract_callouts_stream(request: Request, file: UploadFile = File(...)):
    """符号级高精度提取（SSE流式版）：
    检测完成即推送标注图与全部裁剪图（detected），随后逐批推送解析进度（progress/digits），
    最终推送合并结果（result）。批量多图调用，显著减少请求次数与总耗时。
    """
    import time as _time
    import asyncio

    content_type = (file.content_type or "").lower()
    if not (content_type.startswith("image/") or content_type == "application/pdf"):
        raise HTTPException(status_code=400, detail="只支持图片和PDF文件")
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件过大，最大50MB")
    ext = os.path.splitext(file.filename)[1] or ".pdf"
    temp_path = UPLOAD_DIR / f"upload_{int(_time.time())}{ext}"
    with temp_path.open("wb") as buf:
        buf.write(content)

    loop = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event: str, data):
        loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    def run_extraction():
        t0 = _time.time()
        try:
            cached = callout_service.find_cached(str(temp_path))
            if cached:
                cached["cached"] = True
                emit("start", {"message": "命中缓存：该文件此前已提取过，直接返回结果（零模型调用）"})
                emit("detected", {"task_id": cached["task_id"],
                                  "annotated_images": cached["annotated_images"],
                                  "symbols": []})
                emit("result", cached)
                return
            emit("start", {"message": "开始符号检测..."})
            result = callout_service.extract_stream(str(temp_path), emit)
            result["elapsed_seconds"] = round(_time.time() - t0, 1)
            result["source_file"] = file.filename
        except Exception as e:
            import traceback
            traceback.print_exc()
            emit("error", {"message": str(e)})
        finally:
            emit("done", {})
            try:
                os.remove(temp_path)
            except OSError:
                pass

    import threading
    threading.Thread(target=run_extraction, daemon=True).start()

    async def event_gen():
        while True:
            event, data = await queue.get()
            try:
                if await request.is_disconnected():
                    print("[SSE] 客户端已断开，停止推送（后台任务继续完成并写缓存）")
                    break
            except Exception:
                pass
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
            if event == "done":
                break

    return StreamingResponse(event_gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/callouts/confirm")
async def confirm_callouts(payload: dict):
    """保存符号级核对结果到后端历史记录（strategy=callout_confirm）
    body: {source_file, rows: [...]}"""
    rows = payload.get("rows") or []
    if not rows:
        raise HTTPException(status_code=400, detail="没有可保存的行")
    result = {
        "dimensions": {"table_headers": ["序号", "尺寸", "上公差", "下公差"], "rows": rows},
        "metadata": {"document_type": "符号级核对结果", "confirmed_count": len(rows)},
    }
    task_id = save_history(payload.get("source_file") or "未命名", result, strategy="callout_confirm")
    return {"task_id": task_id, "saved_count": len(rows)}


@app.get("/api/callouts/latest")
async def latest_callouts(filename: Optional[str] = None):
    """查询最近一次符号级核对结果（供信息提取页合入尺寸表）。
    filename：按文件名精确匹配（忽略大小写/空格），不匹配则返回空，避免A图纸核对结果误入B图纸。"""
    import re as _re

    def norm(name):
        return _re.sub(r'[\s_\-（）()]', '', (name or '')).lower()

    target = norm(filename)
    records = list_history()
    for rec in records:
        if rec.get("strategy") != "callout_confirm":
            continue
        if target and norm(rec.get("filename")) != target:
            continue
        detail = get_history(rec["id"])
        rows = (detail or {}).get("extracted_data", {}).get("dimensions", {}).get("rows", [])
        return {"task_id": rec["id"], "filename": rec.get("filename"), "created_at": rec.get("created_at"), "rows": rows}
    return {"rows": []}


@app.post("/api/callouts/reread")
async def callouts_reread(payload: dict):
    """人工调整裁剪框后重读单个符号。body: {task_id, page, x, y, w, h, digit?, seq?}（pt坐标）"""
    task_id = payload.get("task_id")
    if not task_id:
        raise HTTPException(400, "缺少task_id")
    try:
        from starlette.concurrency import run_in_threadpool
        result = await run_in_threadpool(
            phased_service.reread, task_id, int(payload.get("page", 0)),
            float(payload.get("x", 0)), float(payload.get("y", 0)),
            float(payload.get("w", 0)), float(payload.get("h", 0)),
            payload.get("digit"), payload.get("seq"))
        return result
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/extract-callouts")
async def extract_callouts(file: UploadFile = File(...)):
    """符号级高精度尺寸提取：
    OpenCV检测带圈序号 → 双问法精读（圈号/紧邻尺寸）→ 两轮投票。
    返回逐行结果（含裁剪图URL与低置信标记），供前端人工逐行确认。
    """
    import time as _time
    content_type = (file.content_type or "").lower()
    if not (content_type.startswith("image/") or content_type == "application/pdf"):
        raise HTTPException(status_code=400, detail="只支持图片和PDF文件")
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件过大，最大50MB")
    ext = os.path.splitext(file.filename)[1] or ".pdf"
    temp_path = UPLOAD_DIR / f"upload_{int(_time.time())}{ext}"
    with temp_path.open("wb") as buf:
        buf.write(content)
    try:
        t0 = _time.time()
        result = callout_service.extract(str(temp_path))
        result["elapsed_seconds"] = round(_time.time() - t0, 1)
        result["source_file"] = file.filename
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"符号级提取失败: {e}")
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


def _fmt_confirmed(confirmed_dims):
    """把前端传来的核对行JSON数组转成 '序号:标注原文' 文本"""
    if not confirmed_dims:
        return ""
    try:
        import json as _j
        rows = _j.loads(confirmed_dims)
        lines = []
        for r in rows:
            seq = r.get("序号")
            raw = (r.get("标注原文") or "").strip()
            if seq is not None and raw:
                lines.append(f"序号{seq}: {raw}")
        return "\n".join(lines)
    except Exception:
        return ""


@app.post("/api/extract-stream")
async def extract_image_info_stream(
    file: UploadFile = File(...),
    strategy: Optional[str] = Query("llm_only", description="提取策略: llm_only, ocr_priority, llm_priority, ocr_only"),
    stop_request: Optional[str] = Query(None, description="停止请求信号"),
    confirmed_dims: Optional[str] = Form(None, description="第一步核对的尺寸清单(JSON行数组)，用于增强解读")
):
    """
    上传图片或PDF并提取结构化信息（流式返回）

    Args:
        file: 文件（支持jpg、png、pdf等格式）
        strategy: 提取策略 (llm_only, ocr_priority, llm_priority, ocr_only)
        stop_request: 停止请求信号

    Returns:
        SSE流式返回提取进度和结果
    """

    # 检查是否收到停止信号
    if stop_request:
        print("收到停止请求信号")
        # 返回停止事件的SSE流
        async def stop_stream():
            yield f"event: stopped\ndata: {json.dumps({'message': '提取已停止', 'timestamp': time.time()}, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            stop_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "X-Accel-Buffering": "no"
            }
        )

    print(f"收到流式提取请求: {file.filename}, 类型: {file.content_type}, 策略: {strategy}")

    # 验证文件类型
    content_type = file.content_type.lower()
    if not (content_type.startswith("image/") or content_type == "application/pdf"):
        raise HTTPException(status_code=400, detail="只支持图片文件（jpg、png）和PDF文件")

    # 检查文件大小（50MB限制）
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
    file_content = await file.read()
    file_size = len(file_content)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"文件过大，最大支持50MB")

    # 重置文件指针
    await file.seek(0)

    # 保存临时文件
    import time
    file_ext = os.path.splitext(file.filename)[1]
    temp_path = UPLOAD_DIR / f"upload_{int(time.time())}{file_ext}"

    try:
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        async def event_stream():
            """SSE事件流生成器"""
            try:
                # 发送开始事件
                yield f"event: start\ndata: {json.dumps({'filename': file.filename, 'size': file_size})}\n\n"

                # 异步队列桥接：提取线程 -> 事件循环。
                # 不能用阻塞queue.get轮询，否则提取期间事件循环被占死，健康检查等请求全部超时。
                import asyncio
                loop = asyncio.get_event_loop()
                aq: asyncio.Queue = asyncio.Queue()

                def emit_loop(event_type, event_data):
                    loop.call_soon_threadsafe(aq.put_nowait, (event_type, event_data))

                def progress_callback(step, status, data):
                    emit_loop("progress", {
                        'step': step, 'status': status, 'data': data, 'timestamp': time.time()
                    })

                def run_extraction():
                    try:
                        result = extraction_service.extract_stream(
                    str(temp_path), progress_callback, strategy,
                    confirmed_dims=_fmt_confirmed(confirmed_dims))
                        emit_loop("complete", result)
                    except Exception as e:
                        emit_loop("error", str(e))
                    finally:
                        if temp_path.exists():
                            temp_path.unlink()
                            print(f"清理临时文件: {temp_path}")
                        emit_loop("done", None)

                import threading
                threading.Thread(target=run_extraction, daemon=True).start()

                # 真异步等待，不阻塞事件循环
                while True:
                    event_type, event_data = await aq.get()
                    if event_type == "progress":
                        yield f"event: progress\ndata: {json.dumps(event_data, ensure_ascii=False)}\n\n"
                    elif event_type == "complete":
                        try:
                            save_history(file.filename or "未知文件", event_data, strategy)
                        except Exception as save_error:
                            print(f"保存历史记录失败: {save_error}")
                        yield f"event: complete\ndata: {json.dumps(event_data, ensure_ascii=False)}\n\n"
                    elif event_type == "error":
                        yield f"event: error\ndata: {json.dumps({'error': event_data}, ensure_ascii=False)}\n\n"
                    elif event_type == "done":
                        break

            except Exception as e:
                print(f"流式提取过程出错: {str(e)}")
                import traceback
                traceback.print_exc()
                error_data = {'error': str(e), 'timestamp': time.time()}
                yield f"event: error\ndata: {json.dumps(error_data, ensure_ascii=False)}\n\n"

            finally:
                # 不在这里清理临时文件，让run_extraction线程处理
                pass

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "X-Accel-Buffering": "no"  # 禁用nginx缓冲
            }
        )

    except Exception as e:
        print(f"流式提取初始化出错: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"流式提取失败: {str(e)}")


@app.post("/api/extract")
async def extract_image_info(
    file: UploadFile = File(...),
    strategy: Optional[str] = Query("llm_only", description="提取策略: llm_only, ocr_priority, llm_priority, ocr_only")
):
    """
    上传图片或PDF并提取结构化信息

    Args:
        file: 文件（支持jpg、png、pdf等格式）
        strategy: 提取策略 (llm_only, ocr_priority, llm_priority, ocr_only)

    Returns:
        提取的结构化数据
    """
    print(f"收到文件上传请求: {file.filename}, 类型: {file.content_type}, 策略: {strategy}")

    # 验证文件类型
    content_type = file.content_type.lower()
    if not (content_type.startswith("image/") or content_type == "application/pdf"):
        print(f"文件类型不支持: {content_type}")
        raise HTTPException(status_code=400, detail="只支持图片文件（jpg、png）和PDF文件")

    # 检查文件大小（50MB限制）
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
    file_content = await file.read()
    file_size = len(file_content)
    print(f"文件大小: {file_size} bytes")

    if file_size > MAX_FILE_SIZE:
        print(f"文件过大: {file_size} > {MAX_FILE_SIZE}")
        raise HTTPException(status_code=400, detail=f"文件过大，最大支持50MB")

    # 重置文件指针
    await file.seek(0)

    # 保存临时文件
    temp_path = UPLOAD_DIR / file.filename

    # 处理中文文件名问题
    try:
        temp_path = UPLOAD_DIR / file.filename
        # 如果文件名包含中文，使用时间戳重命名
        if not temp_path.exists() or any(ord(c) > 127 for c in file.filename):
            import time
            file_ext = os.path.splitext(file.filename)[1]
            temp_path = UPLOAD_DIR / f"upload_{int(time.time())}{file_ext}"
    except:
        temp_path = UPLOAD_DIR / file.filename

    try:
        print(f"保存文件到: {temp_path}")
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print("开始调用提取服务...")
        # 调用提取服务，传递策略参数
        options = {"strategy": strategy} if strategy else {}
        result = extraction_service.extract(str(temp_path), options)
        print("提取完成")

        return JSONResponse(content=result)

    except Exception as e:
        print(f"提取过程出错: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"提取失败: {str(e)}")

    finally:
        # 清理临时文件
        if temp_path.exists():
            temp_path.unlink()
            print(f"清理临时文件: {temp_path}")


@app.post("/api/extract-fast")
async def extract_dimensions_fast(file: UploadFile = File(...)):
    """
    快速尺寸提取API - 专治超时问题

    特点：
    - 只提取尺寸数据（最关键的信息）
    - 单次AI调用，预计60秒内完成
    - 适用于复杂图纸如示例4
    """
    import base64
    import io

    print(f"收到快速提取请求: {file.filename}")

    # 验证文件类型
    content_type = file.content_type.lower()
    if not (content_type.startswith("image/") or content_type == "application/pdf"):
        raise HTTPException(status_code=400, detail="只支持图片文件（jpg、png）和PDF文件")

    # 检查文件大小
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
    file_content = await file.read()
    file_size = len(file_content)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"文件过大，最大支持50MB")

    # 重置文件指针
    await file.seek(0)

    # 保存临时文件
    import time
    import os  # 确保导入os模块
    file_ext = os.path.splitext(file.filename)[1]
    temp_path = UPLOAD_DIR / f"upload_{int(time.time())}{file_ext}"

    try:
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print(f"开始快速尺寸提取: {file.filename}")
        start_time = time.time()

        # 只提取尺寸数据的简化提示词
        dimension_only_prompt = """你是专业的工程图纸尺寸提取专家。请仔细分析这张图纸，只提取尺寸数据。

请按以下Markdown表格格式返回：
| 序号 | 尺寸 | 上公差 | 下公差 |
|------|------|--------|--------|
| 1 | 40 | +0.1 | -0.1 |
| 2 | 30.90° | | |

注意事项：
- 尺寸值必须是纯数值，不要提取符号或标签
- 序号使用阿拉伯数字：1、2、3、4、5等
- 优先从表格中提取数据
- 如果没有公差，留空
- 只提取表格中的实际数值尺寸

请仔细查看图纸，提取所有尺寸数据。"""

        # 转换PDF并获取第一页图片
        if content_type == "application/pdf":
            from pdf2image import convert_from_path

            # 转换PDF为PIL Image对象
            pil_images = convert_from_path(str(temp_path), dpi=150)

            if not pil_images:
                raise HTTPException(status_code=400, detail="PDF转换失败")

            # 将第一页PIL Image转换为base64
            first_image = pil_images[0]
            img_buffer = io.BytesIO()
            first_image.save(img_buffer, format='PNG')
            img_buffer.seek(0)

            base64_image = base64.b64encode(img_buffer.read()).decode('utf-8')
        else:
            # 直接读取图片文件
            with open(str(temp_path), "rb") as img_file:
                base64_image = base64.b64encode(img_file.read()).decode('utf-8')

        mime_type = "image/jpeg"

        print("开始AI调用（只提取尺寸数据）...")

        # 调用AI（单次调用，max_tokens=2000）
        from services.llm_client import DeepSeekClient
        import os
        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        client = DeepSeekClient(api_key=api_key or "demo-key", base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))

        response = client._call_deepseek_vision(
            base64_image,
            mime_type,
            dimension_only_prompt,
            max_tokens=2000
        )

        # 解析尺寸数据
        import re
        from datetime import datetime

        dimension_rows = []

        # 解析表格数据
        table_pattern = r'\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|'
        matches = re.findall(table_pattern, response)

        for match in matches:
            seq_num = int(match[0])
            dimension_str = match[1].strip()
            upper_tol = match[2].strip() if len(match) > 2 else ""
            lower_tol = match[3].strip() if len(match) > 3 else ""

            # 解析尺寸数值
            dim_value = 0
            unit = "mm"

            # 提取数值
            value_match = re.search(r'([0-9.]+)', dimension_str)
            if value_match:
                dim_value = float(value_match.group(1))

                # 检测单位
                if '°' in dimension_str or '度' in dimension_str:
                    unit = '°'
                elif '⌀' in dimension_str or 'Φ' in dimension_str or 'φ' in dimension_str:
                    unit = 'mm'

            dimension_rows.append({
                "序号": seq_num,
                "尺寸标准": {
                    "value": dim_value,
                    "unit": unit,
                    "type": "linear"
                },
                "上公差": upper_tol if upper_tol else 0,
                "下公差": lower_tol if lower_tol else 0,
                "is_critical": False
            })

        elapsed_time = time.time() - start_time

        print(f"快速提取完成: {len(dimension_rows)}行尺寸数据, 耗时{elapsed_time:.1f}秒")

        # 返回结果
        result = {
            "extracted_data": {
                "metadata": {
                    "document_type": "工程图纸（快速尺寸提取）",
                    "extraction_timestamp": datetime.now().isoformat(),
                    "extraction_time": elapsed_time,
                    "source_type": "dimensions_only_fast"
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                    "rows": dimension_rows
                },
                "material_coating": {"镀层": {}, "材料": {}},
                "technical_requirements": [],
                "drawing_info": {"客户名称": "", "零件编号": ""}
            }
        }

        return JSONResponse(content=result)

    except Exception as e:
        print(f"快速提取失败: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"快速提取失败: {str(e)}")

    finally:
        # 清理临时文件
        if temp_path.exists():
            temp_path.unlink()
            # 清理转换的图片
            import glob
            for img_file in glob.glob(str(UPLOAD_DIR / "pdf_conversion_*.png")):
                try:
                    os.remove(img_file)
                except:
                    pass


@app.get("/api/health")
async def health_check():
    """健康检查接口"""
    print("健康检查请求")
    return {"status": "healthy", "service": "extraction-api"}


@app.get("/api/history")
async def get_history_list():
    """获取历史任务列表"""
    return list_history()


@app.get("/api/history/{task_id}")
async def get_history_detail(task_id: str):
    """获取历史任务详情"""
    record = get_history(task_id)
    if not record:
        raise HTTPException(status_code=404, detail="历史记录不存在")
    return record


@app.delete("/api/history/{task_id}")
async def delete_history_record(task_id: str):
    """删除历史任务"""
    if not delete_history(task_id):
        raise HTTPException(status_code=404, detail="历史记录不存在")
    return {"message": "删除成功"}

@app.get("/")
async def root():
    """根路径"""
    return {"message": "工程图纸信息提取API", "version": "1.0.0"}


if __name__ == "__main__":
    import uvicorn
    # 端口可通过环境变量覆盖（默认8000）
    _port = int(os.getenv("BACKEND_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=_port)
