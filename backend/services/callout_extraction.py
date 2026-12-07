"""符号级高精度尺寸提取服务（生产版，基于v3.1双问法）：
OpenCV检测带圈序号 → 每符号双问（圈号/紧邻尺寸）→ 两轮投票 → 结构化输出
- 输出带每个符号的裁剪小图（前端逐行确认用）
- 投票分歧/解析失败的行标记 low_confidence
"""
import os
import io
import re
import time
import base64
import json
import uuid
import concurrent.futures as cf
from collections import defaultdict, Counter

import numpy as np
import cv2
import fitz
from PIL import Image
from openai import OpenAI

CALLOUT_DIR = os.path.join("uploads", "callouts")

DIGIT_PROMPT = """图中心是一个圆圈，圆圈里有一个阿拉伯数字。这个数字是几？只回答数字本身（1~20），看不清回答"看不清"。"""

DIGIT_BATCH_PROMPT = """下面提供了{n}张工程图纸的局部小图（按消息中的顺序编号1~{n}），每张图的中心都有一个带数字的圆圈。
请按顺序回答每张图圆圈内的阿拉伯数字，严格每行一条，格式：编号|数字（如 1|5）。
看不清的写 编号|看不清。除结果外不要输出任何其他内容。"""

DIM_PROMPT = """这张小图截自工程图纸，中心符号（可能带圈也可能无圈）旁边有尺寸标注文字。请转写紧邻中心符号的尺寸标注原文：
- 含前缀符号（◇/VD/▱等）、数值、上下公差，如"◇0.827 +0.02 -0.02"、"1.100±0.02"、"VD I 15 10"、"0.03(平面度)"
- 保留完整小数位，仔细核对小数点
- 如果中心是形位公差框（▱/平行度），转写框内公差值和类型
- 看不清写"看不清"，禁止编造。
输出两行：
第1行=标注原文；
第2行=以"描述："开头，一句话（≤30字）说明该尺寸控制零件的什么部位/特性，不确定写"-"。"""

ROUGHNESS_PROMPT = """这张小图截自工程图纸，中心附近有一个表面粗糙度符号（GB/T 131：√基本符号 / √上加横线=去除材料 / √加圆圈=不去除材料）及其参数（如 Ra 1.6、Ra3.2、Rz 6.3）。
请按以下格式转写（只输出一行）：
参数原文|符号类型|完整标注原文
- 参数原文如 "Ra1.6"、"Ra 3.2"、"Rz6.3"
- 符号类型只能是：基本符号 / 去除材料 / 不去除材料 / 看不清
- 例如：Ra1.6|去除材料|√Ra1.6
看不清写 看不清|看不清|看不清，禁止编造。"""

DIM_BATCH_PROMPT = """下面提供了{n}张工程图纸的局部图（按消息中的顺序编号1~{n}），每张图的中心符号（可能带圈也可能无圈）旁边有尺寸标注文字。
请按顺序转写每张图中心符号旁的尺寸标注原文，严格每行一条，格式：编号|标注原文。
- 含前缀符号（◇/VD/▱等）、数值、上下公差，如"◇0.827 +0.02 -0.02"、"1.100±0.02"、"VD I 15 10"、"0.03(平面度)"
- 保留完整小数位，仔细核对小数点；中心是形位公差框（▱/平行度）时转写公差值和类型
- 看不清写 编号|看不清，禁止编造。除结果外不要输出任何其他内容。"""


def _render_pages(path: str, dpi: int = 600):
    if path.lower().endswith(".pdf"):
        doc = fitz.open(path)
        return [Image.open(io.BytesIO(p.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72)).tobytes("png"))) for p in doc]
    return [Image.open(path)]


def _detect_symbols(gray):
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 10)
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    h = gray.shape[0]
    size_min, size_max = h * 0.004, h * 0.02
    out = []
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        area, per = cv2.contourArea(cnt), cv2.arcLength(cnt, True)
        if per == 0:
            continue
        circ = 4 * np.pi * area / (per * per)
        if not (size_min <= cw <= size_max and size_min <= ch <= size_max):
            continue
        if not (0.75 <= cw / max(ch, 1) <= 1.33):
            continue
        if circ < 0.55:
            continue
        inner = binary[y + ch // 4:y + 3 * ch // 4, x + cw // 4:x + 3 * cw // 4]
        if inner.size == 0 or inner.mean() < 8:
            continue
        out.append((x, y, x + cw, y + ch))
    out.sort()
    dedup = []
    for b in out:
        if not any(abs(b[0] - d[0]) < 40 and abs(b[1] - d[1]) < 40 for d in dedup):
            dedup.append(b)
    # 主尺寸聚类过滤：图纸带圈序号尺寸统一，取直径众数±15%的簇，
    # 剔除尺寸明显偏小的噪音（圆孔/圆点等）。无明显众数时全保留。
    if len(dedup) >= 8:
        import collections
        diams = [round((b[2] - b[0]) / 5) * 5 for b in dedup]
        mode_d, mode_n = collections.Counter(diams).most_common(1)[0]
        if mode_n >= max(4, len(dedup) // 4):
            keep = [b for b in dedup if abs((b[2] - b[0]) - mode_d) <= mode_d * 0.15]
            if len(keep) >= 4:
                return keep
    return dedup


def _to_png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _parse_digit(text):
    m = re.search(r'\b(\d{1,2})\b', text or '')
    if m and '看不清' not in (text or ''):
        d = int(m.group(1))
        if 1 <= d <= 20:
            return d
    return None


def _parse_dim(text):
    t = (text or '').strip()
    t = re.sub(r'^第\s*\d+\s*行[：:]\s*', '', t)
    t = t.strip().strip('*_ #')
    if not t or '看不清' in t or '没有' in t or '无法' in t:
        return None
    if not re.search(r'\d+\.\d+|VD|\d⁰|±', t, re.I):
        return None
    return t.split('\n')[0].strip()


def _parse_dim_desc(text: str) -> str:
    """从两行格式的尺寸识别输出中提取描述行"""
    import re as _re
    for line in (text or '').splitlines():
        m = _re.match(r'^\s*描述[：:]\s*(.+?)\s*$', line)
        if m:
            d = m.group(1)
            return '' if d == '-' else d
    return ''


def _parse_dim_structured(dim_text: str) -> dict:
    """把标注原文解析为结构化字段"""
    t = dim_text or ''
    is_critical = ('◇' in t) or ('☆' in t)
    gtype = None
    for g in ('平面度', '平行度', '垂直度'):
        if g in t or (g == '平面度' and '▱' in t):
            gtype = g
            break
    m = re.search(r'(\d+\.?\d*)', t)
    value = float(m.group(1)) if m else None
    upper = lower = None
    pm = re.search(r'±\s*(\d+\.?\d*)', t)
    if pm:
        upper, lower = float(pm.group(1)), -float(pm.group(1))
    else:
        tols = re.findall(r'[+\-−]\s*(\d+\.?\d*)', t.replace('−', '-'))
        if len(tols) >= 2:
            upper, lower = float(tols[0]), -float(tols[1])
        elif len(tols) == 1:
            upper = float(tols[0])
    return {
        "raw": t,
        "value": value,
        "unit": "" if 'VD' in t.upper() else "mm",
        "type": gtype or ("vd" if 'VD' in t.upper() else "linear"),
        "upper_tolerance": upper,
        "lower_tolerance": lower,
        "is_critical": bool(is_critical),
    }


_rough_ocr = None


def _get_rough_ocr():
    global _rough_ocr
    if _rough_ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _rough_ocr = RapidOCR()
    return _rough_ocr


def _find_roughness_anchors(img):
    """用RapidOCR在分块页面中定位含 Ra/Rz/√ 的文本行，返回其中心像素坐标"""
    import tempfile
    W, H = img.size
    TS = 2500
    nx, ny = max(1, (W + TS - 1) // TS), max(1, (H + TS - 1) // TS)
    anchors = []
    ocr = _get_rough_ocr()
    for i in range(nx):
        for j in range(ny):
            x0, y0 = int(W * i / nx), int(H * j / ny)
            x1, y1 = int(W * (i + 1) / nx), int(H * (j + 1) / ny)
            tile = img.crop((x0, y0, x1, y1))
            s = 1.0
            if max(tile.size) > 3800:
                s = 3800 / max(tile.size)
                tile = tile.resize((int(tile.size[0] * s), int(tile.size[1] * s)), Image.LANCZOS)
            # Windows下NamedTemporaryFile句柄占用导致无法删，先save再open
            import tempfile as _tf
            tmp_path = os.path.join(_tf.gettempdir(), f"rough_tile_{i}_{j}_{id(img)%9999}.png")
            tile.save(tmp_path)
            try:
                res, _ = ocr(tmp_path)
            finally:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            for box, txt, _score in (res or []):
                t = (txt or '').replace(' ', '')
                if re.search(r'Ra|RA|Rz|RZ|√', t):
                    xs = [p[0] for p in box]; ys = [p[1] for p in box]
                    anchors.append(((min(xs) + max(xs)) / 2 / s + x0, (min(ys) + max(ys)) / 2 / s + y0))
    return anchors


class CalloutExtractionService:
    def __init__(self):
        self.client = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
        self.model = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

    def _ask(self, prompt, png_bytes):
        b64 = base64.b64encode(png_bytes).decode()
        r = self.client.chat.completions.create(model=self.model, temperature=0.1, max_tokens=8000,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]}])
        return r.choices[0].message.content or ""

    def _ask_dim_fewshot(self, target_png: bytes, prompt: str) -> str:
        from services.llm_client import ask_dim_fewshot
        return ask_dim_fewshot(self.client, self.model, target_png, prompt)

    def _ask_batch(self, prompt_tpl, png_list, jpeg_q=82):
        """一次请求携带多张图，返回 {序号(1-based): 文本}。
        大图压成JPEG降低payload（PNG的2000x1200裁剪一张约1.5MB，批传太慢）。"""
        n = len(png_list)
        content = [{"type": "text", "text": prompt_tpl.format(n=n)}]
        for b in png_list:
            img = Image.open(io.BytesIO(b))
            if max(img.size) > 900:  # wide裁剪用JPEG；tight小图保持PNG
                buf = io.BytesIO()
                img.convert('RGB').save(buf, format='JPEG', quality=jpeg_q)
                mime, data = 'image/jpeg', buf.getvalue()
            else:
                mime, data = 'image/png', b
            b64 = base64.b64encode(data).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        r = self.client.chat.completions.create(model=self.model, temperature=0.1, max_tokens=8000,
            messages=[{"role": "user", "content": content}])
        out = {}
        for line in (r.choices[0].message.content or "").splitlines():
            m = re.match(r'^\s*(\d{1,2})\s*[|｜:：]\s*(.+?)\s*$', line)
            if m:
                idx, val = int(m.group(1)), m.group(2)
                # 模型有时把编号重复写进答案（如 "8|8 (0.5)"），去掉前导编号
                val = re.sub(r'^\d{1,2}\s+(?=\S)', '', val)
                out[idx] = val
        return out

    @staticmethod
    def _chunks(lst, size):
        for i in range(0, len(lst), size):
            yield i, lst[i:i + size]

    def extract_stream(self, file_path: str, emit, rounds: int = 2,
                       digit_batch: int = 1, dim_batch: int = 1):
        """流式符号级提取。
        注：实测多图分批的编号对齐不稳（召回显著下降），默认逐图调用（batch=1）；
            如需分批可显式传 digit_batch/dim_batch > 1。
        emit(event, data) 事件：
          detected  — 符号检测完成，data 含 annotated_images 与 symbols（含裁剪图URL）
          progress  — 批次进度 {stage, done, total}
          digits    — 某轮圈号结果 {sym_idx: digit}
          result    — 最终合并结果（同extract()返回）
        """
        task_id = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        out_dir = os.path.join(CALLOUT_DIR, task_id)
        os.makedirs(out_dir, exist_ok=True)

        t_start = time.time()
        pages = _render_pages(file_path)
        dpi_scale = 72 / 600

        # ---------- 阶段1：检测 + 裁剪落盘（完成后立即推送） ----------
        symbols_meta = []
        annotated_urls = []
        for p_idx, img in enumerate(pages):
            gray = np.array(img.convert('L'))
            symbols = _detect_symbols(gray)
            W, H = img.size
            arr = np.array(img.convert('RGB'))
            for x0, y0, x1, y1 in symbols:
                cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
                ov = arr.copy()
                cv2.rectangle(ov, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (128, 128, 128), -1)
                arr = cv2.addWeighted(ov, 0.45, arr, 0.55, 0)
                cv2.rectangle(arr, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (96, 96, 96), 2)
                tight = img.crop((max(0, cx - 60), max(0, cy - 60), min(W, cx + 60), min(H, cy + 60)))
                tight = tight.resize((tight.size[0] * 4, tight.size[1] * 4), Image.LANCZOS)
                wide = img.crop((max(0, cx - 500), max(0, cy - 300), min(W, cx + 500), min(H, cy + 300)))
                # 1.5x放大且限长边1500px：图片token约为2x方案的1/3，实测足够读清
                wide = wide.resize((int(wide.size[0] * 1.5), int(wide.size[1] * 1.5)), Image.LANCZOS)
                if max(wide.size) > 1500:
                    _s = 1500 / max(wide.size)
                    wide = wide.resize((int(wide.size[0] * _s), int(wide.size[1] * _s)), Image.LANCZOS)
                sym_idx = len(symbols_meta)
                sp = os.path.join(out_dir, f"sym_{sym_idx:02d}.png")
                dp = os.path.join(out_dir, f"dim_{sym_idx:02d}.png")
                open(sp, "wb").write(_to_png_bytes(tight))
                open(dp, "wb").write(_to_png_bytes(wide))
                symbols_meta.append({
                    "page": p_idx,
                    "box_pt": [round(v * dpi_scale, 1) for v in (x0, y0, x1, y1)],
                    "tight": _to_png_bytes(tight),
                    "wide": _to_png_bytes(wide),
                    "symbol_crop": f"/uploads/callouts/{task_id}/sym_{sym_idx:02d}.png",
                    "dim_crop": f"/uploads/callouts/{task_id}/dim_{sym_idx:02d}.png",
                })
            ann_path = os.path.join(out_dir, f"annotated_p{p_idx}.png")
            Image.fromarray(arr).resize((W // 3, H // 3), Image.LANCZOS).save(ann_path)
            annotated_urls.append(f"/uploads/callouts/{task_id}/annotated_p{p_idx}.png")

        emit("detected", {
            "task_id": task_id,
            "annotated_images": annotated_urls,
            "symbols": [{"idx": i, "page": m["page"], "box_pt": m["box_pt"],
                         "symbol_crop": m["symbol_crop"], "dim_crop": m["dim_crop"]}
                        for i, m in enumerate(symbols_meta)],
        })

        # ---------- 阶段2：省调用模式 ----------
        # 2a. 圈号先行：只问便宜的小裁剪图；圈里无数字的符号（基准符号/噪音）直接跳过尺寸精读
        results = defaultdict(lambda: defaultdict(list))
        n_sym = len(symbols_meta)

        def run_jobs(jobs, stage="parsing"):
            """[(kind, sym_idx, img_bytes)] 并发执行，返回失败数。dim用few-shot示例版"""
            failed = 0
            def _ask_one(k, b):
                if k == "digit":
                    return self._ask(DIGIT_PROMPT, b)
                return self._ask_dim_fewshot(b, DIM_PROMPT)
            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(_ask_one, k, b): (k, i) for k, i, b in jobs}
                for n, fut in enumerate(cf.as_completed(futs), 1):
                    k, i = futs[fut]
                    try:
                        results[i][k].append(fut.result())
                        if k == "digit":
                            emit("digits", {"round": 0, "digits": {str(i): _parse_digit(results[i]["digit"][-1])}})
                    except Exception:
                        failed += 1
                    emit("progress", {"stage": stage, "done": n, "total": len(jobs), "failed": failed})
            return failed

        # 2a. 第一轮圈号（全部符号，小图便宜）
        failed = run_jobs([("digit", i, symbols_meta[i]["tight"]) for i in range(n_sym)], stage="digit_round")
        has_digit = [i for i in range(n_sym) if [d for d in map(_parse_digit, results[i]["digit"]) if d]]
        emit("progress", {"stage": "digit_round1", "done": len(has_digit), "total": n_sym,
                          "message": f"圈号过滤：{n_sym}个符号中{len(has_digit)}个为带圈数字"})
        # 2b. 第一轮尺寸（只问有圈号的符号）
        failed += run_jobs([("dim", i, symbols_meta[i]["wide"]) for i in has_digit], stage="dim_round")
        # 2c. 自适应二轮：只重问缺失项
        if rounds >= 2:
            missing_digit = [i for i in range(n_sym) if i not in has_digit and i in range(n_sym)]
            missing_dim = [i for i in has_digit if not [d for d in map(_parse_dim, results[i]["dim"]) if d]]
            retry = []
            for i in missing_digit:
                # 圈号失败的用6x高倍重裁再试一次
                m = symbols_meta[i]
                img0 = pages[m["page"]]
                W0, H0 = img0.size
                cx = int((m["box_pt"][0] + m["box_pt"][2]) / 2 * 600 / 72)
                cy = int((m["box_pt"][1] + m["box_pt"][3]) / 2 * 600 / 72)
                z = img0.crop((max(0, cx - 45), max(0, cy - 45), min(W0, cx + 45), min(H0, cy + 45)))
                z = z.resize((z.size[0] * 6, z.size[1] * 6), Image.LANCZOS)
                retry.append(("digit", i, _to_png_bytes(z)))
            retry += [("dim", i, symbols_meta[i]["wide"]) for i in missing_dim]
            if retry:
                emit("progress", {"stage": "retry", "done": 0, "total": len(retry), "failed": failed})
                failed += run_jobs(retry, stage="fallback")
        total_batches = n_sym + len(has_digit)

        # ---------- 阶段2.5：单图兜底（批量回复编号对齐不稳的符号单独重问） ----------
        missing = [i for i in range(n_sym)
                   if not [d for d in map(_parse_digit, results[i]["digit"]) if d]
                   or not [d for d in map(_parse_dim, results[i]["dim"]) if d]]
        if missing:
            emit("progress", {"stage": "fallback", "done": 0, "total": len(missing), "failed": 0})
            fallback_jobs = []
            for i in missing:
                need_digit = not [d for d in map(_parse_digit, results[i]["digit"]) if d]
                need_dim = not [d for d in map(_parse_dim, results[i]["dim"]) if d]
                if need_digit:
                    fallback_jobs.append(("digit", i, symbols_meta[i]["tight"]))
                if need_dim:
                    fallback_jobs.append(("dim", i, symbols_meta[i]["wide"]))
            done_fb = 0
            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(self._ask, DIGIT_PROMPT if k == "digit" else DIM_PROMPT, b): (k, i) for k, i, b in fallback_jobs}
                for fut in cf.as_completed(futs):
                    k, i = futs[fut]
                    try:
                        results[i][k].append(fut.result())
                    except Exception:
                        pass
                    done_fb += 1
                    if done_fb % 10 == 0:
                        emit("progress", {"stage": "fallback", "done": done_fb, "total": len(fallback_jobs), "failed": 0})

        # ---------- 阶段3：投票 + 结构化 ----------
        rows = []
        for sym_idx, meta in enumerate(symbols_meta):
            digits = [d for d in map(_parse_digit, results[sym_idx]["digit"]) if d]
            dims = [d for d in map(_parse_dim, results[sym_idx]["dim"]) if d]
            if not digits or not dims:
                continue
            digit_counts = Counter(digits)
            seq, digit_top = digit_counts.most_common(1)[0]
            dim_counts = Counter(dims)
            dim_top, dim_votes = dim_counts.most_common(1)[0]
            low_conf = (digit_top < len(digits)) or (dim_votes < len(dims))
            parsed = _parse_dim_structured(dim_top)
            # 描述：从该符号的全部识别输出中取第一条非空描述
            desc = next((d for d in (_parse_dim_desc(t) for t in results[sym_idx]["dim"]) if d), '')
            rows.append({
                "序号": seq,
                "标注原文": parsed["raw"],
                "尺寸标准": {"value": parsed["value"], "unit": parsed["unit"], "type": parsed["type"]},
                "上公差": parsed["upper_tolerance"],
                "下公差": parsed["lower_tolerance"],
                "is_critical": parsed["is_critical"],
                "page": meta["page"],
                "box_pt": meta["box_pt"],
                "symbol_crop": meta["symbol_crop"],
                "dim_crop": meta["dim_crop"],
                "digit_votes": dict(digit_counts),
                "dim_votes": dim_votes,
                "low_confidence": bool(low_conf),
                "描述": desc or (parsed.get("note") or ""),
            })
        by_seq = {}
        for row in rows:
            cur = by_seq.get(row["序号"])
            if cur is None or row["dim_votes"] > cur["dim_votes"]:
                by_seq[row["序号"]] = row
        rows = [by_seq[k] for k in sorted(by_seq)]

        # ---------- 阶段4：表面粗糙度符号识别（GB/T 131） ----------
        try:
            rough_rows = self._extract_roughness(pages, out_dir, task_id, emit)
            rows.extend(rough_rows)
        except Exception as e:
            print(f"[粗糙度] 识别失败(跳过): {e}")

        result = {
            "task_id": task_id,
            "annotated_images": annotated_urls,
            "rows": rows,
            "stats": {"symbols": n_sym, "batches": total_batches, "failed_batches": failed},
            "elapsed_seconds": round(time.time() - t_start, 1),
        }
        emit("result", result)
        # 写缓存元数据（同文件重复上传直接回缓存，零模型调用）
        try:
            import hashlib
            with open(file_path, "rb") as f:
                md5 = hashlib.md5(f.read()).hexdigest()
            with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
                json.dump({"md5": md5, "task_id": task_id, "result": result}, f, ensure_ascii=False)
        except Exception as e:
            print(f"[缓存写入失败] {e}")
        return result

    @staticmethod
    def find_cached(file_path: str):
        """按文件md5查找历史符号级提取结果，命中返回result，否则None"""
        import hashlib
        import glob
        try:
            with open(file_path, "rb") as f:
                md5 = hashlib.md5(f.read()).hexdigest()
            for meta_path in sorted(glob.glob(os.path.join(CALLOUT_DIR, "*", "meta.json")), reverse=True):
                try:
                    with open(meta_path, encoding="utf-8") as f:
                        meta = json.load(f)
                    if meta.get("md5") == md5:
                        return meta.get("result")
                except Exception:
                    continue
        except Exception:
            pass
        return None

    def _extract_roughness(self, pages, out_dir, task_id, emit):
        """GB/T 131 表面粗糙度符号识别：OCR定位Ra/Rz文本 → 裁剪 → 视觉精读符号类型"""
        all_rows = []
        for p_idx, img in enumerate(pages):
            anchors = _find_roughness_anchors(img)
            # 去重（距离<300px视为同一处）
            uniq = []
            for cx, cy in anchors:
                if not any((cx - ux) ** 2 + (cy - uy) ** 2 < 300 ** 2 for ux, uy in uniq):
                    uniq.append((cx, cy))
            if not uniq:
                continue
            emit("progress", {"stage": "roughness", "done": 0, "total": len(uniq), "failed": 0})
            W, H = img.size

            def read_rough(ac):
                cx, cy = ac
                c = img.crop((max(0, int(cx) - 450), max(0, int(cy) - 250), min(W, int(cx) + 450), min(H, int(cy) + 250)))
                c = c.resize((c.size[0] * 2, c.size[1] * 2), Image.LANCZOS)
                return self._ask(ROUGHNESS_PROMPT, _to_png_bytes(c))

            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                for (ac, out) in zip(uniq, ex.map(read_rough, uniq)):
                    m = re.match(r'^\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*$', (out or '').strip())
                    if not m or '看不清' in m.group(2):
                        continue
                    param, stype, raw = m.group(1), m.group(2), m.group(3)
                    vm = re.search(r'(\d+\.?\d*)', param)
                    all_rows.append({
                        "序号": None,
                        "标注原文": raw,
                        "尺寸标准": {"value": float(vm.group(1)) if vm else param,
                                      "unit": "μm", "type": "surface_roughness",
                                      "note": f"{stype} {param}"},
                        "上公差": None,
                        "下公差": None,
                        "is_critical": False,
                        "page": p_idx,
                        "box_pt": [round(ac[0] * 72 / 600, 1), round(ac[1] * 72 / 600, 1), 0, 0],
                        "symbol_crop": f"/uploads/callouts/{task_id}/rough_p{p_idx}_{int(ac[0])}_{int(ac[1])}.png",
                        "dim_crop": f"/uploads/callouts/{task_id}/rough_p{p_idx}_{int(ac[0])}_{int(ac[1])}.png",
                        "digit_votes": {},
                        "dim_votes": 1,
                        "low_confidence": False,
                    })
                    cx, cy = int(ac[0]), int(ac[1])
                    c = img.crop((max(0, cx - 450), max(0, cy - 250), min(W, cx + 450), min(H, cy + 250)))
                    c = c.resize((c.size[0] * 2, c.size[1] * 2), Image.LANCZOS)
                    open(os.path.join(out_dir, f"rough_p{p_idx}_{cx}_{cy}.png"), "wb").write(_to_png_bytes(c))
            emit("progress", {"stage": "roughness", "done": len(uniq), "total": len(uniq), "failed": 0})
        return all_rows

    def extract(self, file_path: str, rounds: int = 2, progress=None) -> dict:
        """主入口。返回 {task_id, annotated_image, rows:[...]}"""
        task_id = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        out_dir = os.path.join(CALLOUT_DIR, task_id)
        os.makedirs(out_dir, exist_ok=True)

        pages = _render_pages(file_path)
        dpi_scale = 72 / 600  # 像素->pt

        # 1) 检测符号 + 生成裁剪
        jobs = []          # (kind, sym_idx, round, bytes)
        symbols_meta = []  # 每符号元数据
        annotated_paths = []
        for p_idx, img in enumerate(pages):
            gray = np.array(img.convert('L'))
            symbols = _detect_symbols(gray)
            W, H = img.size
            arr = np.array(img.convert('RGB'))
            for s_idx, (x0, y0, x1, y1) in enumerate(symbols):
                cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
                # 灰色标注
                ov = arr.copy()
                cv2.rectangle(ov, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (128, 128, 128), -1)
                arr = cv2.addWeighted(ov, 0.45, arr, 0.55, 0)
                cv2.rectangle(arr, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (96, 96, 96), 2)
                # 裁剪
                tight = img.crop((max(0, cx - 60), max(0, cy - 60), min(W, cx + 60), min(H, cy + 60)))
                tight = tight.resize((tight.size[0] * 4, tight.size[1] * 4), Image.LANCZOS)
                wide = img.crop((max(0, cx - 500), max(0, cy - 300), min(W, cx + 500), min(H, cy + 300)))
                # 1.5x放大且限长边1500px：图片token约为2x方案的1/3，实测足够读清
                wide = wide.resize((int(wide.size[0] * 1.5), int(wide.size[1] * 1.5)), Image.LANCZOS)
                if max(wide.size) > 1500:
                    _s = 1500 / max(wide.size)
                    wide = wide.resize((int(wide.size[0] * _s), int(wide.size[1] * _s)), Image.LANCZOS)
                sym_idx = len(symbols_meta)
                symbols_meta.append({
                    "page": p_idx,
                    "box_pt": [round(v * dpi_scale, 1) for v in (x0, y0, x1, y1)],
                    "tight": _to_png_bytes(tight),
                    "wide": _to_png_bytes(wide),
                })
                for r in range(rounds):
                    jobs.append(("digit", sym_idx, r, _to_png_bytes(tight)))
                    jobs.append(("dim", sym_idx, r, _to_png_bytes(wide)))
            # 标注图分块保存（避免超大png）
            ann_path = os.path.join(out_dir, f"annotated_p{p_idx}.png")
            Image.fromarray(arr).resize((W // 3, H // 3), Image.LANCZOS).save(ann_path)
            annotated_paths.append(ann_path)
            if progress:
                progress(f"第{p_idx+1}页检测到 {len(symbols)} 个符号")

        # 2) 并发双问
        results = defaultdict(lambda: defaultdict(list))
        failed = 0
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(self._ask, DIGIT_PROMPT if k == "digit" else DIM_PROMPT, b): (k, i, r) for k, i, r, b in jobs}
            for n, fut in enumerate(cf.as_completed(futs), 1):
                k, i, r = futs[fut]
                try:
                    results[i][k].append(fut.result())
                except Exception:
                    failed += 1
                if progress and n % 20 == 0:
                    progress(f"解析进度 {n}/{len(jobs)}")

        # 3) 投票 + 结构化
        rows = []
        for sym_idx, meta in enumerate(symbols_meta):
            digits = [d for d in map(_parse_digit, results[sym_idx]["digit"]) if d]
            dims = [d for d in map(_parse_dim, results[sym_idx]["dim"]) if d]
            if not digits or not dims:
                continue  # 非带圈数字符号（基准/噪音），跳过
            digit_counts = Counter(digits)
            seq, digit_top = digit_counts.most_common(1)[0]
            dim_counts = Counter(dims)
            dim_top, dim_votes = dim_counts.most_common(1)[0]
            low_conf = (digit_top < len(digits)) or (dim_votes < len(dims))
            parsed = _parse_dim_structured(dim_top)
            # 落盘裁剪小图
            sp = os.path.join(out_dir, f"sym_{sym_idx:02d}.png")
            dp = os.path.join(out_dir, f"dim_{sym_idx:02d}.png")
            open(sp, "wb").write(meta["tight"])
            open(dp, "wb").write(meta["wide"])
            rows.append({
                "序号": seq,
                "标注原文": parsed["raw"],
                "尺寸标准": {"value": parsed["value"], "unit": parsed["unit"], "type": parsed["type"]},
                "上公差": parsed["upper_tolerance"],
                "下公差": parsed["lower_tolerance"],
                "is_critical": parsed["is_critical"],
                "page": meta["page"],
                "box_pt": meta["box_pt"],
                "symbol_crop": f"/uploads/callouts/{task_id}/sym_{sym_idx:02d}.png",
                "dim_crop": f"/uploads/callouts/{task_id}/dim_{sym_idx:02d}.png",
                "digit_votes": dict(digit_counts),
                "dim_votes": dim_votes,
                "low_confidence": bool(low_conf),
                "描述": desc or (parsed.get("note") or ""),
            })
        # 同序号多符号时按票数取优
        by_seq = {}
        for r in rows:
            cur = by_seq.get(r["序号"])
            if cur is None or r["dim_votes"] > cur["dim_votes"]:
                by_seq[r["序号"]] = r
        rows = [by_seq[k] for k in sorted(by_seq)]

        return {
            "task_id": task_id,
            "annotated_images": [f"/uploads/callouts/{task_id}/annotated_p{i}.png" for i in range(len(annotated_paths))],
            "rows": rows,
            "stats": {"symbols": len(symbols_meta), "calls": len(jobs), "failed_calls": failed},
        }
