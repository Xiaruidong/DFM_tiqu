"""两步法v3.1：符号检测(OpenCV) → 每符号双问（圈号/紧邻尺寸）→ 投票合并
不做几何配对：圈号与尺寸分别由两个专用裁剪+提示词获得。
"""
import os, sys, json, time, base64, re, io, shutil
from collections import defaultdict
from dotenv import load_dotenv
load_dotenv()
import numpy as np
from openai import OpenAI
import concurrent.futures as cf
from PIL import Image
import cv2
import fitz

client = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
MODEL = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

TRUTH = {1:("1.100",0.02,-0.02),2:("VD I 15 10",None,None),3:("2.060",0.04,-0.02),4:("0.600",0.03,-0.01),
         5:("0.830",0.02,-0.02),6:("0.146",0.02,-0.02),7:("0.827",0.02,-0.02),8:("0.500",0,0),9:("1.500",0,0),
         10:("0.03",None,None),11:("0.03",None,None),12:("0.03",None,None),13:("1.1",0.02,-0.02)}


def detect_textlines(gray):
    """形态学梯度+水平膨胀找文字行框（分块处理避免全局OTSU失效）"""
    H, W = gray.shape
    TS = 2500
    nx, ny = max(1,(W+TS-1)//TS), max(1,(H+TS-1)//TS)
    lines = []
    for i in range(nx):
        for j in range(ny):
            x0, y0 = int(W*i/nx), int(H*j/ny)
            x1, y1 = int(W*(i+1)/nx), int(H*(j+1)/ny)
            tile = gray[y0:y1, x0:x1]
            grad = cv2.morphologyEx(tile, cv2.MORPH_GRADIENT, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
            _, bw = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            bw = cv2.dilate(bw, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3)))
            contours, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                if not (14 <= h <= 80): continue
                if not (25 <= w <= 600): continue
                if w/h < 1.2: continue
                fill = cv2.contourArea(cnt) / max(w*h, 1)
                if not (0.1 < fill < 0.95): continue
                lines.append((x+x0, y+y0, x+w+x0, y+h+y0))
    return lines

DIGIT_PROMPT = """图中心是一个圆圈，圆圈里有一个阿拉伯数字。这个数字是几？只回答数字本身（1~20），看不清回答"看不清"。"""
DIM_PROMPT = """这张小图截自工程图纸，中心符号（可能带圈也可能无圈）旁边有尺寸标注文字。请转写紧邻中心符号的尺寸标注原文：
- 含前缀符号（◇/VD/▱等）、数值、上下公差，如"◇0.827 +0.02 -0.02"、"1.100±0.02"、"VD I 15 10"、"0.03(平面度)"
- 保留完整小数位，仔细核对小数点
- 如果中心是形位公差框（▱/平行度），转写框内公差值和类型
- 看不清写"看不清"，禁止编造。只输出标注原文，不要解释。"""

def render(pdf, dpi=600):
    doc = fitz.open(pdf)
    return [Image.open(io.BytesIO(p.get_pixmap(matrix=fitz.Matrix(dpi/72, dpi/72)).tobytes("png"))) for p in doc]

def detect_symbols(gray):
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 10)
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    h = gray.shape[0]
    size_min, size_max = h*0.004, h*0.02
    out = []
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        area, per = cv2.contourArea(cnt), cv2.arcLength(cnt, True)
        if per == 0: continue
        circ = 4*np.pi*area/(per*per)
        if not (size_min <= cw <= size_max and size_min <= ch <= size_max): continue
        if not (0.75 <= cw/max(ch,1) <= 1.33): continue
        if circ < 0.55: continue
        inner = binary[y+ch//4:y+3*ch//4, x+cw//4:x+3*cw//4]
        if inner.size == 0 or inner.mean() < 8: continue
        out.append((x, y, x+cw, y+ch))
    out.sort()
    dedup = []
    for b in out:
        if not any(abs(b[0]-d[0]) < 40 and abs(b[1]-d[1]) < 40 for d in dedup):
            dedup.append(b)
    return dedup

def ask(prompt, img_bytes):
    b64 = base64.b64encode(img_bytes).decode()
    r = client.chat.completions.create(model=MODEL, temperature=0.1, max_tokens=8000,
        messages=[{"role":"user","content":[{"type":"text","text":prompt},
            {"type":"image_url","image_url":{"url":f"data:image/png;base64,{b64}"}}]}])
    return r.choices[0].message.content or ""

def to_png(img):
    buf = io.BytesIO(); img.save(buf, format="PNG"); return buf.getvalue()

def parse_dim(text):
    t = (text or "").strip()
    t = re.sub(r'^第\s*\d+\s*行[：:]\s*', '', t)
    t = t.strip().strip('*_ #')
    if not t or '看不清' in t or '没有' in t or '无法' in t:
        return None
    if not re.search(r'\d+\.\d+|VD|\d⁰|±', t, re.I):
        return None
    return t.split('\n')[0].strip()

def parse_digit(text):
    m = re.search(r'\b(\d{1,2})\b', text or '')
    if m and '看不清' not in (text or ''):
        d = int(m.group(1))
        if 1 <= d <= 20: return d
    return None

def run(pdf="../示例4-图纸.pdf", rounds=2):
    pages = render(pdf)
    img = pages[0]
    gray = np.array(img.convert('L'))
    t0 = time.time()
    symbols = detect_symbols(gray)
    textlines = detect_textlines(gray)
    print(f"符号 {len(symbols)} 个, 文字行 {len(textlines)} 条")
    W, H = img.size

    jobs = []  # (type, symbol_idx, bytes)
    for idx, (x0, y0, x1, y1) in enumerate(symbols):
        cx, cy = (x0+x1)//2, (y0+y1)//2
        # 找符号上方/右侧最近的1~2条文字行作为数值候选
        cands = []
        for (tx0, ty0, tx1, ty1) in textlines:
            tcx, tcy = (tx0+tx1)/2, (ty0+ty1)/2
            dx, dy = tcx-cx, tcy-cy
            if -320 < dy < -20 and abs(dx) < 500:      # 正上方
                score = abs(dx)*0.5 + abs(dy+150)
            elif 20 < dx < 500 and abs(dy) < 160:       # 右侧
                score = abs(dy)*0.5 + dx
            else:
                continue
            cands.append((score, (tx0, ty0, tx1, ty1)))
        cands.sort()
        for r in range(rounds):
            # 紧裁符号 4x
            tight = img.crop((max(0,cx-60), max(0,cy-60), min(W,cx+60), min(H,cy+60)))
            tight = tight.resize((tight.size[0]*4, tight.size[1]*4), Image.LANCZOS)
            jobs.append(("digit", idx, r, to_png(tight)))
            # 候选文字行紧裁 4x 精读（至多2条）
            for ci, (_, tb) in enumerate(cands[:2]):
                tx0, ty0, tx1, ty1 = tb
                pad = 40
                tc = img.crop((max(0,tx0-pad), max(0,ty0-pad), min(W,tx1+pad), min(H,ty1+pad)))
                tc = tc.resize((tc.size[0]*4, tc.size[1]*4), Image.LANCZOS)
                jobs.append((f"dim{ci}", idx, r, to_png(tc)))
            if not cands:
                wide = img.crop((max(0,cx-500), max(0,cy-350), min(W,cx+500), min(H,cy+250)))
                wide = wide.resize((wide.size[0]*2, wide.size[1]*2), Image.LANCZOS)
                jobs.append(("dim0", idx, r, to_png(wide)))

    print(f"共 {len(jobs)} 次调用...")
    results = defaultdict(lambda: defaultdict(list))  # idx -> type -> [outputs]
    with cf.ThreadPoolExecutor(4) as ex:
        futs = {ex.submit(ask, DIGIT_PROMPT if k=="digit" else DIM_PROMPT, b): (k, idx, r) for k, idx, r, b in jobs}  # dim0/dim1同用DIM_PROMPT
        for fut in cf.as_completed(futs):
            k, idx, r = futs[fut]
            key = "digit" if k == "digit" else "dim"
            try: results[idx][key].append(fut.result())
            except Exception as e: print(f"[{k}{idx}] 失败: {e}")

    # 每个符号：digit多数票 + dim多数票
    final = {}
    debug_pairs = {}
    for idx in results:
        digits = [d for d in map(parse_digit, results[idx]["digit"]) if d]
        dims = [d for d in map(parse_dim, results[idx]["dim"]) if d]
        if not digits: continue
        seq = max(set(digits), key=digits.count)
        if dims:
            dim = max(set(dims), key=dims.count)
            final[seq] = dim
            debug_pairs[seq] = (digits, dims)

    print("\n===== 最终结果 =====")
    rec = val = 0
    for s in sorted(TRUTH):
        tv, tu, tl = TRUTH[s]
        g = final.get(s)
        if g is None:
            print(f"  {s}: ✗ 未召回"); continue
        rec += 1
        if 'VD' in tv: ok = 'VD' in g.upper()
        else:
            m = re.search(r'\d+\.?\d*', g)
            ok = bool(m) and abs(float(m.group()) - float(tv)) <= 0.0005
        val += ok
        print(f"  {s}: {'✓' if ok else '✗'} 提取={g} 真={tv}")
    print(f"\n召回: {rec}/13  数值准确: {val}/13  耗时{time.time()-t0:.0f}s")
    json.dump({str(k): v for k, v in final.items()}, open("../test_results/v3_结果.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    run(rounds=int(sys.argv[1]) if len(sys.argv) > 1 else 2)
