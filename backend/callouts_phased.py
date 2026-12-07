"""符号级提取两阶段流程（人工校验插入在圈号识别之后）：
阶段1  POST /api/callouts/phase1  上传文件 → 检测+圈号识别 → 返回符号列表（停，等人工）
人工   前端：删错/改号/点击标注图补漏
阶段2  POST /api/callouts/phase2  提交确认的符号+新增点位 → 尺寸精读+粗糙度 → 最终行

任务状态落盘 uploads/callouts/<task>/state.json（含源文件副本），阶段2可跨请求恢复。
"""
import os
import io
import json
import time
import uuid
import base64
import concurrent.futures as cf
from collections import Counter, defaultdict

import numpy as np
import cv2
import fitz
from PIL import Image

from services.callout_extraction import (
    _parse_dim_desc,
    CALLOUT_DIR, DIGIT_PROMPT, DIM_PROMPT, ROUGHNESS_PROMPT,
    _render_pages, _detect_symbols, _to_png_bytes, _parse_digit, _parse_dim,
    _parse_dim_structured, _find_roughness_anchors, _get_rough_ocr,
)

VIEW_CTX_PROMPT = (
    "这是一张工程图纸的整页视图。请简要解读（5行以内要点，不要展开）：\n"
    "1. 包含哪几个视图（主视/侧视/俯视/局部放大等）及大致位置；\n"
    "2. 零件的大致形状和尺寸量级（如：环形磁铁，尺寸多在0.5~2mm量级）；\n"
    "3. 尺寸标注的主要分布区域；\n"
    "4. 公差风格（如：多为±0.02，部分单侧负公差）；\n"
    "5. 是否有以文字说明形式给出的尺寸（指出大致位置）。\n"
    "只输出要点，禁止编造具体数值。"
)

DESC_GEN_PROMPT = (
    "这是工程图纸整页。下面是已提取的尺寸清单（格式：序号|标注原文）。"
    "请为每个序号写一句简短描述（该尺寸控制零件的什么部位/什么特性，"
    "可结合视图位置与整体解读；不超过30字，不确定就写'-'）。"
    "只输出：序号|描述，每行一条。清单：" + chr(10)
)

DIRECT_TILE_PROMPT = (
    "这是工程图纸的一个局部切片。请列出切片内所有【尺寸标注】——"
    "即数值型标注：线性尺寸(如 10.5±0.1)、直径(⌀20)、半径(R3)、角度(45°)、"
    "螺纹(M4)、倒角(C0.5)、形位公差框(0.03)、粗糙度(Ra1.6)。"
    "每个标注输出一行：类型|标注原文|位置。"
    "位置=该标注文字中心在本切片内的百分比坐标（x%,y%），格式如 35,62。"
    "技术要求长文字、材料表格内容不要列。没有尺寸标注则只输出：无。禁止编造。"
)

PHASE1_TIMEOUT_NOTE = "阶段1包含检测+圈号识别，通常30-90秒"


def _crop_symbol(img, cx, cy, half=60, zoom=4):
    W, H = img.size
    c = img.crop((max(0, cx - half), max(0, cy - half), min(W, cx + half), min(H, cy + half)))
    return c.resize((c.size[0] * zoom, c.size[1] * zoom), Image.LANCZOS)


class PhasedCalloutService:
    def __init__(self, callout_service):
        self.svc = callout_service  # 复用其 _ask / _ask_batch 客户端

    # ---------- 阶段1：检测 + 圈号 ----------
    def phase1(self, file_path: str) -> dict:
        task_id = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        out_dir = os.path.join(CALLOUT_DIR, task_id)
        os.makedirs(out_dir, exist_ok=True)

        # 保存源文件副本供阶段2使用
        ext = os.path.splitext(file_path)[1] or ".pdf"
        src = os.path.join(out_dir, "source" + ext)
        with open(file_path, "rb") as f, open(src, "wb") as g:
            g.write(f.read())

        pages = _render_pages(src)
        dpi_scale = 72 / 600
        symbols = []  # [{idx,page,box_px,symbol_crop}]
        annotated_urls = []
        for p_idx, img in enumerate(pages):
            gray = np.array(img.convert('L'))
            boxes = _detect_symbols(gray)
            W, H = img.size
            arr = np.array(img.convert('RGB'))
            for x0, y0, x1, y1 in boxes:
                cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
                ov = arr.copy()
                cv2.rectangle(ov, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (128, 128, 128), -1)
                arr = cv2.addWeighted(ov, 0.45, arr, 0.55, 0)
                cv2.rectangle(arr, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (96, 96, 96), 2)
                idx = len(symbols)
                sp = os.path.join(out_dir, f"sym_{idx:02d}.png")
                open(sp, "wb").write(_to_png_bytes(_crop_symbol(img, cx, cy)))
                symbols.append({
                    "idx": idx, "page": p_idx,
                    "box_px": [int(x0), int(y0), int(x1), int(y1)],
                    "cx": int(cx), "cy": int(cy),
                    "symbol_crop": f"/uploads/callouts/{task_id}/sym_{idx:02d}.png",
                })
            ann = os.path.join(out_dir, f"annotated_p{p_idx}.png")
            Image.fromarray(arr).resize((W // 3, H // 3), Image.LANCZOS).save(ann)
            annotated_urls.append(f"/uploads/callouts/{task_id}/annotated_p{p_idx}.png")

        # 圈号识别（并发，全部符号）
        digit_votes = defaultdict(list)

        def ask_digit(sym):
            img = pages[sym["page"]]
            png = _to_png_bytes(_crop_symbol(img, sym["cx"], sym["cy"]))
            return sym["idx"], self.svc._ask(DIGIT_PROMPT, png)

        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            for idx, text in ex.map(ask_digit, symbols):
                d = _parse_digit(text)
                if d:
                    digit_votes[idx].append(d)

        out_symbols = []
        for s in symbols:
            votes = digit_votes.get(s["idx"], [])
            guess, low = (None, False)
            if votes:
                guess = Counter(votes).most_common(1)[0][0]
                low = Counter(votes).most_common(1)[0][1] < len(votes)
            out_symbols.append({**s, "digit_guess": guess, "digit_uncertain": low})

        # 模式判别（基于完整圈号结果）：
        # callout = 圈号命中率高 且 序号像连续编号（含1、去重后>=3个）
        guesses = [s["digit_guess"] for s in out_symbols if s["digit_guess"]]
        distinct = set(guesses)
        hit_rate = len(guesses) / max(len(out_symbols), 1)
        looks_serial = 1 in distinct and len(distinct) >= 3
        mode = "callout" if (hit_rate >= 0.4 and looks_serial) else "direct"
        print(f"[阶段1] 模式判别: {mode}（符号{len(out_symbols)}个，圈号命中{len(guesses)}个"
              f"({hit_rate:.0%})，去重序号{sorted(distinct)[:10]}）")

        if mode == "direct":
            return self._phase1_direct(task_id, out_dir, src, pages, annotated_urls)

        state = {
            "task_id": task_id, "source": src, "pages": len(pages), "mode": "callout",
            "symbols": [{k: s[k] for k in ("idx", "page", "box_px", "cx", "cy", "symbol_crop")}
                        for s in symbols],
            "digit_guess": {str(s["idx"]): s["digit_guess"] for s in out_symbols},
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        with open(os.path.join(out_dir, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)

        page_sizes = []
        for p in pages:
            # 图片输入无pt坐标，按600dpi换算回pt保持一致
            page_sizes.append([round(p.size[0] * 72 / 600, 1), round(p.size[1] * 72 / 600, 1)])
        return {"task_id": task_id, "annotated_images": annotated_urls, "symbols": out_symbols,
                "page_sizes": page_sizes, "mode": "callout"}

    def _phase1_direct(self, task_id, out_dir, src, pages, annotated_urls):
        """直接标注式图纸：切片让模型定位尺寸文本锚点，生成无圈号条目"""
        import numpy as _np
        anchors = []  # (page_idx, cx_px, cy_px, raw)

        def ask_tile(p_idx, tile_img, off_x, off_y, tw, th):
            im = tile_img
            if max(im.size) > 1800:
                _s = 1800 / max(im.size)
                im = im.resize((int(im.size[0] * _s), int(im.size[1] * _s)), Image.LANCZOS)
            out = self.svc._ask(DIRECT_TILE_PROMPT, _to_png_bytes(im))
            found = []
            for line in (out or "").splitlines():
                parts = [x.strip() for x in line.split("|")]
                if len(parts) != 3 or parts[0] in ("无", ""):
                    continue
                dtype, raw, pos = parts
                if "看不清" in raw or not raw:
                    continue
                try:
                    xy = pos.rstrip("%").split(",")
                    fx, fy = float(xy[0]) / 100.0, float(xy[1]) / 100.0
                except Exception:
                    continue
                cx = off_x + fx * tw
                cy = off_y + fy * th
                found.append((p_idx, cx, cy, raw, dtype))
            return found

        for p_idx, img in enumerate(pages):
            W, H = img.size
            N, OV = 3, 0.15
            tiles = []
            for i in range(N):
                for j in range(N):
                    x0 = max(0, int(W * i / N - W * OV / N)); x1 = min(W, int(W * (i + 1) / N + W * OV / N))
                    y0 = max(0, int(H * j / N - H * OV / N)); y1 = min(H, int(H * (j + 1) / N + H * OV / N))
                    tiles.append((img.crop((x0, y0, x1, y1)), x0, y0, x1 - x0, y1 - y0))
            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(ask_tile, p_idx, t[0], t[1], t[2], t[3], t[4]): None for t in tiles}
                for f in cf.as_completed(futs):
                    try:
                        anchors.extend(f.result())
                    except Exception:
                        continue

        # 去重：同页距离<120px视为同一标注
        uniq = []
        for a in anchors:
            if not any(a[0] == u[0] and (a[1]-u[1])**2 + (a[2]-u[2])**2 < 120**2 for u in uniq):
                uniq.append(a)
        print(f"[阶段1-direct] 锚点数: {len(uniq)}")

        out_symbols = []
        state_symbols = []
        for k, (p_idx, cx, cy, raw, dtype) in enumerate(uniq):
            img = pages[p_idx]
            W, H = img.size
            tight = img.crop((max(0, int(cx-160)), max(0, int(cy-90)), min(W, int(cx+160)), min(H, int(cy+90))))
            tight = tight.resize((tight.size[0]*2, tight.size[1]*2), Image.LANCZOS)
            sp = os.path.join(out_dir, f"sym_{k:02d}.png")
            open(sp, "wb").write(_to_png_bytes(tight))
            entry = {
                "idx": k, "page": p_idx,
                "box_px": [int(cx-160), int(cy-90), int(cx+160), int(cy+90)],
                "cx": int(cx), "cy": int(cy),
                "symbol_crop": f"/uploads/callouts/{task_id}/sym_{k:02d}.png",
                "digit_guess": None, "digit_uncertain": False,
                "raw_guess": raw, "type_guess": dtype,
            }
            out_symbols.append(entry)
            state_symbols.append({kk: entry[kk] for kk in ("idx", "page", "box_px", "cx", "cy", "symbol_crop")})

        state = {
            "task_id": task_id, "source": src, "pages": len(pages), "mode": "direct",
            "symbols": state_symbols, "digit_guess": {},
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        with open(os.path.join(out_dir, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        page_sizes = [[round(im.size[0] * 72 / 600, 1), round(im.size[1] * 72 / 600, 1)] for im in pages]
        return {"task_id": task_id, "annotated_images": annotated_urls, "symbols": out_symbols,
                "page_sizes": page_sizes, "mode": "direct"}

    # ---------- 阶段2：按用户确认的符号做尺寸精读 ----------
    def phase2(self, task_id: str, symbols_in: list, added_points: list) -> dict:
        state_path = os.path.join(CALLOUT_DIR, task_id, "state.json")
        if not os.path.exists(state_path):
            raise FileNotFoundError(f"任务不存在或已过期: {task_id}")
        print(f"[阶段2] 收到: symbols={[(i.get('idx'), i.get('digit')) for i in symbols_in]}, added={[(p.get('page'), p.get('x'), p.get('y'), p.get('w'), p.get('digit')) for p in (added_points or [])]}")
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
        mode = state.get("mode", "callout")
        pages = _render_pages(state["source"])
        out_dir = os.path.join(CALLOUT_DIR, task_id)

        # 合并符号：用户保留的（可带人工改的digit） + 新增点位
        targets = []  # {idx, page, cx, cy, digit(user优先)}
        for item in symbols_in:
            idx = item.get("idx")
            meta = next((s for s in state["symbols"] if s["idx"] == idx), None)
            if not meta:
                continue
            digit = item.get("digit")
            if digit is None:
                digit = (state.get("digit_guess") or {}).get(str(idx))
            targets.append({**meta, "digit": digit, "user_digit": item.get("digit")})
        for pt in added_points or []:
            idx = 9000 + len(targets)
            cx = int(pt.get("x", 0) * 600 / 72)  # 前端传pt坐标（PDF页面坐标系）
            cy = int(pt.get("y", 0) * 600 / 72)
            p_idx = int(pt.get("page", 0))
            img = pages[p_idx]
            # 用户框选（带w/h）时按框的尺寸裁剪；点选则默认±60px
            half = 60
            if pt.get("w") and pt.get("h"):
                half = max(40, int(max(pt["w"], pt["h"]) * 600 / 72 / 2) + 15)
            sp = os.path.join(out_dir, f"sym_{idx:02d}.png")
            open(sp, "wb").write(_to_png_bytes(_crop_symbol(img, cx, cy, half=half)))
            digit = None
            try:
                ud = pt.get("digit")
                if ud not in (None, ""):
                    digit = int(ud)  # 人工直接给了序号则优先，跳过自动识别
                else:
                    digit = _parse_digit(self.svc._ask(DIGIT_PROMPT, _to_png_bytes(_crop_symbol(img, cx, cy, half=half))))
            except Exception:
                pass
            targets.append({"idx": idx, "page": p_idx, "cx": cx, "cy": cy,
                            "symbol_crop": f"/uploads/callouts/{task_id}/sym_{idx:02d}.png",
                            "digit": digit, "user_digit": pt.get("digit")})

        # 前置：整图解读（为逐符号识别提供全局上下文：视图布局/尺寸量级/公差风格）
        view_ctx = ""
        try:
            import concurrent.futures as _cfv

            def read_page_ctx(p_idx):
                img0 = pages[p_idx]
                im = img0.copy()
                if max(im.size) > 1400:
                    sc = 1400 / max(im.size)
                    im = im.resize((int(im.size[0] * sc), int(im.size[1] * sc)), Image.LANCZOS)
                return self.svc._ask(VIEW_CTX_PROMPT, _to_png_bytes(im))

            with _cfv.ThreadPoolExecutor(max_workers=2) as exv:
                ctxs = list(exv.map(read_page_ctx, range(len(pages))))
            view_ctx = "\n".join(c for c in ctxs if c)[:1200]
            print(f"[阶段2] 整图解读完成: {view_ctx[:120]}...")
        except Exception as e:
            print(f"[阶段2] 整图解读失败(跳过): {e}")

        dim_prompt_ctx = DIM_PROMPT + (("\n\n【图纸整体背景（供参考，禁止照抄其中数值）】\n" + view_ctx) if view_ctx else "")

        # 尺寸精读（两轮投票）
        dim_votes = defaultdict(list)
        dim_descs = defaultdict(list)

        def ask_dim(t):
            img = pages[t["page"]]
            W, H = img.size
            wide = img.crop((max(0, t["cx"] - 700), max(0, t["cy"] - 420), min(W, t["cx"] + 700), min(H, t["cy"] + 420)))
            wide = wide.resize((int(wide.size[0] * 1.5), int(wide.size[1] * 1.5)), Image.LANCZOS)
            if max(wide.size) > 1600:
                sc = 1600 / max(wide.size)
                wide = wide.resize((int(wide.size[0] * sc), int(wide.size[1] * sc)), Image.LANCZOS)
            dp = os.path.join(out_dir, f"dim_{t['idx']:02d}.png")
            open(dp, "wb").write(_to_png_bytes(wide))
            return t["idx"], self.svc._ask_dim_fewshot(_to_png_bytes(wide), dim_prompt_ctx)

        # 第一轮：常规窗口（±700x420）
        round1 = targets if mode == "direct" else [t for t in targets if t.get("digit") is not None]
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            for idx, text in ex.map(ask_dim, round1):
                m = _parse_dim(text)
                if m:
                    dim_votes[idx].append(m)
                _d = _parse_dim_desc(text)
                if _d:
                    dim_descs[idx].append(_d)

        # 第二轮（自适应升级）：第一轮未读出的直接用更大窗口（±900x560）重读，
        # 不再重复同窗口——同窗重试对"窗口里没内容"的场景无意义
        def ask_dim_wide(t):
            img = pages[t["page"]]
            W, H = img.size
            wide = img.crop((max(0, t["cx"] - 900), max(0, t["cy"] - 560), min(W, t["cx"] + 900), min(H, t["cy"] + 560)))
            wide = wide.resize((int(wide.size[0] * 1.2), int(wide.size[1] * 1.2)), Image.LANCZOS)
            if max(wide.size) > 1800:
                sc = 1800 / max(wide.size)
                wide = wide.resize((int(wide.size[0] * sc), int(wide.size[1] * sc)), Image.LANCZOS)
            dp = os.path.join(out_dir, f"dim_{t['idx']:02d}.png")
            open(dp, "wb").write(_to_png_bytes(wide))
            return t["idx"], self.svc._ask_dim_fewshot(_to_png_bytes(wide), dim_prompt_ctx)

        retry_targets = [t for t in targets
                         if (mode == "direct" or t.get("digit") is not None) and not dim_votes.get(t["idx"])]
        if retry_targets:
            print(f"[阶段2] 第一轮{len(round1)}个中{len(retry_targets)}个未读出，升级大窗口重读...")
            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                for idx, text in ex.map(ask_dim_wide, retry_targets):
                    m = _parse_dim(text)
                    if m:
                        dim_votes[idx].append(m)
                    _d = _parse_dim_desc(text)
                    if _d:
                        dim_descs[idx].append(_d)

        rows = []
        skipped = []
        _auto_no = 0
        for t in targets:
            if t.get("digit") is None and mode != "direct":
                skipped.append({"idx": t["idx"], "序号": None, "reason": "圈号未识别且未人工填写",
                                "symbol_crop": t["symbol_crop"]})
                continue
            dims = dim_votes.get(t["idx"], [])
            if not dims:
                skipped.append({"idx": t["idx"], "序号": t["digit"], "reason": "尺寸标注两轮均未读出（可人工补填或重试）",
                                "symbol_crop": t["symbol_crop"],
                                "dim_crop": f"/uploads/callouts/{task_id}/dim_{t['idx']:02d}.png"})
                continue
            dim_top, votes = Counter(dims).most_common(1)[0]
            parsed = _parse_dim_structured(dim_top)
            rows.append({
                "序号": (t["digit"] if t.get("digit") is not None else f"D{t['idx']+1:02d}"), "标注原文": parsed["raw"],
                "尺寸标准": {"value": parsed["value"], "unit": parsed["unit"], "type": parsed["type"]},
                "上公差": parsed["upper_tolerance"], "下公差": parsed["lower_tolerance"],
                "is_critical": parsed["is_critical"], "page": t["page"],
                "symbol_crop": t["symbol_crop"],
                "dim_crop": f"/uploads/callouts/{task_id}/dim_{t['idx']:02d}.png",
                "dim_votes": votes, "low_confidence": votes < len(dims), "描述": next(iter(dim_descs.get(t["idx"], [])), ""),
            })
        # 同序号去重（保留票数高的），被合并的也进skipped报告
        by_seq = {}
        for r in rows:
            cur = by_seq.get(r["序号"])
            if cur is None:
                by_seq[r["序号"]] = r
            else:
                loser, winner = (cur, r) if cur["dim_votes"] >= r["dim_votes"] else (r, cur)
                by_seq[r["序号"]] = winner
                skipped.append({"idx": None, "序号": r["序号"], "reason": f"与序号{r['序号']}的另一处标注重复，已合并（保留识别更稳定的一处）",
                                "symbol_crop": loser["symbol_crop"], "dim_crop": loser["dim_crop"]})
        rows = [by_seq[k] for k in sorted(by_seq, key=lambda x: (x is None, x))]
        # 兜底：仍无数值的（文字描述型尺寸），转写描述文字为 text_note 行
        TEXT_NOTE_PROMPT = (
            "这张小图截自工程图纸，中心是一个带圈数字序号，旁边的尺寸信息用较长的文字描述"
            "（不是简短的数值标注）。请转写三行：第一行=圆圈内的数字；"
            "第二行=该序号对应的完整文字描述原文；"
            "第三行=以'描述：'开头，把该文字描述提炼成一句不超过30字的要点（保留关键数值和条件）。"
            "看不清写看不清，禁止编造。"
        )
        import re as _re2

        def ask_text_note(t):
            img = pages[t["page"]]
            W, H = img.size
            c = img.crop((max(0, t["cx"] - 900), max(0, t["cy"] - 560), min(W, t["cx"] + 900), min(H, t["cy"] + 560)))
            c = c.resize((int(c.size[0] * 1.2), int(c.size[1] * 1.2)), Image.LANCZOS)
            dp = os.path.join(out_dir, f"dim_{t['idx']:02d}.png")
            open(dp, "wb").write(_to_png_bytes(c))
            return t, self.svc._ask(TEXT_NOTE_PROMPT, _to_png_bytes(c))

        note_targets = [t for t in targets
                        if (mode == "direct" or t.get("digit") is not None) and not dim_votes.get(t["idx"])]
        if note_targets:
            print(f"[阶段2] {len(note_targets)} 个疑似文字描述型尺寸，转写文字...")
            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                for t, out in ex.map(ask_text_note, note_targets):
                    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
                    dm = _re2.search(r'\d{1,2}', lines[0] if lines else '')
                    desc = lines[1] if len(lines) > 1 else ''
                    polished = ''
                    for _l in lines[2:]:
                        _pm = _re2.match(r'^描述[：:]\s*(.+)$', _l)
                        if _pm:
                            polished = _pm.group(1)
                            break
                    if not dm or not desc or '看不清' in desc:
                        continue
                    rows.append({
                        "序号": t["digit"], "标注原文": desc,
                        "尺寸标准": {"value": None, "unit": "", "type": "text_note",
                                      "note": "文字描述型尺寸"},
                        "描述": polished or desc[:40],
                        "上公差": None, "下公差": None, "is_critical": False, "page": t["page"],
                        "symbol_crop": t["symbol_crop"],
                        "dim_crop": f"/uploads/callouts/{task_id}/dim_{t['idx']:02d}.png",
                        "dim_votes": 1, "low_confidence": True,
                    })
            rows.sort(key=lambda r: (r["序号"] is None, r["序号"] if isinstance(r["序号"], int) else 0))



        # 逐行描述生成（一次调用：整页+行清单 → 每个序号一句话描述）
        try:
            if rows:
                desc_prompt = DESC_GEN_PROMPT
                rows_list = NL1.join(f"{r.get('序号')}|{r.get('标注原文','')}" for r in _need_desc if r.get('序号') is not None)
                page0 = pages[0].copy()
                if max(page0.size) > 1400:
                    _sc = 1400 / max(page0.size)
                    page0 = page0.resize((int(page0.size[0]*_sc), int(page0.size[1]*_sc)), Image.LANCZOS)
                out = self.svc._ask(desc_prompt + NL1 + rows_list, _to_png_bytes(page0))
                import re as _rd
                desc_map = {}
                for line in (out or '').splitlines():
                    dm = _rd.match(r'^\s*(\d{1,2})\s*\|\s*(.+?)\s*$', line)
                    if dm:
                        desc_map[int(dm.group(1))] = dm.group(2)
                for r in _need_desc:
                    _fallback = ((r.get('标注原文') or '')[:40]
                                 if (r.get('尺寸标准') or {}).get('type') == 'text_note'
                                 else ((r.get('尺寸标准') or {}).get('note') or ''))
                    r['描述'] = desc_map.get(r.get('序号'), _fallback)
                print(f"[阶段2] 生成行描述 {len(desc_map)} 条")
        except Exception as e:
            print(f"[阶段2] 描述生成失败(跳过): {e}")
            for r in rows:
                if not r.get('描述'):
                    r['描述'] = ((r.get('标注原文') or '')[:40]
                                 if (r.get('尺寸标准') or {}).get('type') == 'text_note'
                                 else ((r.get('尺寸标准') or {}).get('note') or ''))

        # 粗糙度
        rough_rows = []
        try:
            rough_rows = self._roughness(pages, out_dir, task_id)
            rows.extend(rough_rows)
        except Exception as e:
            print(f"[粗糙度] 跳过: {e}")

        return {"task_id": task_id, "rows": rows, "skipped": skipped,
                "stats": {"symbols_kept": len(symbols_in), "symbols_added": len(added_points or []),
                          "rows": len(rows), "skipped": len(skipped)}}

    def reread(self, task_id: str, page: int, x: float, y: float, w: float, h: float,
               digit=None, seq=None) -> dict:
        """人工调整裁剪框后重读一个符号：x/y为框中心pt，w/h为框尺寸pt"""
        import re as _re
        state_path = os.path.join(CALLOUT_DIR, task_id, "state.json")
        if not os.path.exists(state_path):
            raise FileNotFoundError(f"任务不存在或已过期: {task_id}")
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
        pages_ = _render_pages(state["source"])
        img = pages_[page]
        W, H = img.size
        cx = int(x * 600 / 72)
        cy = int(y * 600 / 72)
        half = max(40, int(max(w, h) * 600 / 72 / 2) + 15)
        out_dir = os.path.join(CALLOUT_DIR, task_id)
        rid = f"rr{int(time.time() * 1000) % 100000}"

        # 符号紧裁
        sp = os.path.join(out_dir, f"sym_{rid}.png")
        tight = _crop_symbol(img, cx, cy, half=half)
        open(sp, "wb").write(_to_png_bytes(tight))

        # 圈号：未给序号则识别
        d = digit
        if d in (None, ""):
            try:
                d = _parse_digit(self.svc._ask(DIGIT_PROMPT, _to_png_bytes(tight)))
            except Exception:
                d = None
        if seq is not None:
            d = seq

        # 尺寸：用户框外扩一个margin作上下文
        mx = int(w * 600 / 72 / 2) + 700
        my = int(h * 600 / 72 / 2) + 420
        wide = img.crop((max(0, cx - mx), max(0, cy - my), min(W, cx + mx), min(H, cy + my)))
        wide = wide.resize((int(wide.size[0] * 1.5), int(wide.size[1] * 1.5)), Image.LANCZOS)
        if max(wide.size) > 1600:
            sc = 1600 / max(wide.size)
            wide = wide.resize((int(wide.size[0] * sc), int(wide.size[1] * sc)), Image.LANCZOS)
        dp = os.path.join(out_dir, f"dim_{rid}.png")
        open(dp, "wb").write(_to_png_bytes(wide))

        row = None
        alternates = []
        try:
            # 三路投票（不同temperature），多数一致优先，分歧时附候选供人工选择
            import concurrent.futures as _cf
            wide_bytes = _to_png_bytes(wide)
            with _cf.ThreadPoolExecutor(max_workers=3) as _ex:
                _futs = [_ex.submit(self.svc.client.chat.completions.create,
                                    model=self.svc.model, temperature=t, max_tokens=8000,
                                    messages=[{"role": "user", "content": [
                                        {"type": "text", "text": DIM_PROMPT},
                                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(wide_bytes).decode()}}]}])
                         for t in (0.1, 0.3, 0.6)]
                _reads = []
                for _f in _futs:
                    try:
                        _reads.append(_f.result().choices[0].message.content or "")
                    except Exception:
                        pass
            _dims = [d for d in (_parse_dim(r) for r in _reads) if d]
            dim_raw = None
            if _dims:
                from collections import Counter as _C
                dim_raw, _top = _C(_dims).most_common(1)[0]
                alternates = [d for d in set(_dims) if d != dim_raw][:2]
            m = dim_raw
            if m:
                parsed = _parse_dim_structured(m)
                row = {
                    "序号": d, "标注原文": parsed["raw"],
                    "尺寸标准": {"value": parsed["value"], "unit": parsed["unit"], "type": parsed["type"]},
                    "上公差": parsed["upper_tolerance"], "下公差": parsed["lower_tolerance"],
                    "is_critical": parsed["is_critical"], "page": page,
                    "symbol_crop": f"/uploads/callouts/{task_id}/sym_{rid}.png",
                    "dim_crop": f"/uploads/callouts/{task_id}/dim_{rid}.png",
                    "dim_votes": 1, "low_confidence": False,
                }
        except Exception:
            pass
        if not row:
            # 文字描述兜底
            try:
                out = self.svc._ask(
                    "这张小图截自工程图纸，中心符号旁有尺寸信息。请转写该尺寸标注的完整原文"
                    "（数值型如◇0.827±0.02，或长文字描述）。只输出原文，禁止编造。",
                    _to_png_bytes(wide))
                t = (out or "").strip().splitlines()[0][:120] if out and out.strip() else ""
                if t and "看不清" not in t:
                    row = {
                        "序号": d, "标注原文": t, "描述": t[:40],
                        "尺寸标准": {"value": None, "unit": "", "type": "text_note", "note": "人工调整框重读"},
                        "上公差": None, "下公差": None, "is_critical": False, "page": page,
                        "symbol_crop": f"/uploads/callouts/{task_id}/sym_{rid}.png",
                        "dim_crop": f"/uploads/callouts/{task_id}/dim_{rid}.png",
                        "dim_votes": 1, "low_confidence": True,
                    }
            except Exception:
                pass
        if not row:
            raise RuntimeError("重读失败：新框内未读出尺寸，请调整框或使用人工填写")
        row["alternates"] = alternates
        return row

    def _roughness(self, pages, out_dir, task_id):
        all_rows = []
        for p_idx, img in enumerate(pages):
            anchors = _find_roughness_anchors(img)
            uniq = []
            for cx, cy in anchors:
                if not any((cx - ux) ** 2 + (cy - uy) ** 2 < 300 ** 2 for ux, uy in uniq):
                    uniq.append((cx, cy))
            if not uniq:
                continue
            W, H = img.size

            def read_rough(ac):
                cx, cy = ac
                c = img.crop((max(0, int(cx) - 450), max(0, int(cy) - 250), min(W, int(cx) + 450), min(H, int(cy) + 250)))
                c = c.resize((c.size[0] * 2, c.size[1] * 2), Image.LANCZOS)
                return ac, self.svc._ask(ROUGHNESS_PROMPT, _to_png_bytes(c))

            import re as _re
            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                for (ac, out) in ex.map(lambda a: read_rough(a), uniq):
                    m = _re.match(r'^\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*$', (out or '').strip())
                    if not m or '看不清' in m.group(2):
                        continue
                    param, stype, raw = m.group(1), m.group(2), m.group(3)
                    vm = _re.search(r'(\d+\.?\d*)', param)
                    cx, cy = int(ac[0]), int(ac[1])
                    c = img.crop((max(0, cx - 450), max(0, cy - 250), min(W, cx + 450), min(H, cy + 250)))
                    c = c.resize((c.size[0] * 2, c.size[1] * 2), Image.LANCZOS)
                    open(os.path.join(out_dir, f"rough_p{p_idx}_{cx}_{cy}.png"), "wb").write(_to_png_bytes(c))
                    all_rows.append({
                        "序号": None, "标注原文": raw,
                        "尺寸标准": {"value": float(vm.group(1)) if vm else param, "unit": "μm",
                                      "type": "surface_roughness", "note": f"{stype} {param}"},
                        "上公差": None, "下公差": None, "is_critical": False, "page": p_idx,
                        "symbol_crop": f"/uploads/callouts/{task_id}/rough_p{p_idx}_{cx}_{cy}.png",
                        "dim_crop": f"/uploads/callouts/{task_id}/rough_p{p_idx}_{cx}_{cy}.png",
                        "dim_votes": 1, "low_confidence": False,
                    })
        return all_rows
