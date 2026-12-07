"""两步法v2：符号检测(OpenCV) + 数值定位(PaddleOCR) + 空间配对 + 逐对放大精读(视觉模型)
配对由几何距离确定，模型只负责精读，规避序号-数值错位。"""
import os, sys, json, time, base64, re, io, shutil
from collections import defaultdict
from dotenv import load_dotenv
load_dotenv()
import numpy as np
from openai import OpenAI
import concurrent.futures as cf
from PIL import Image
import fitz
# OCR隔离到子进程执行（见ocr_worker.py），主进程不加载paddle，避免与cv2的DLL冲突
import subprocess as _sp
import cv2

client = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
MODEL = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

TRUTH = {1:("1.100",0.02,-0.02),2:("VD I 15 10",None,None),3:("2.060",0.04,-0.02),4:("0.600",0.03,-0.01),
         5:("0.830",0.02,-0.02),6:("0.146",0.02,-0.02),7:("0.827",0.02,-0.02),8:("0.500",0,0),9:("1.500",0,0),
         10:("0.03",None,None),11:("0.03",None,None),12:("0.03",None,None),13:("1.1",0.02,-0.02)}

DIM_PAT = re.compile(r'^\(?\d{1,2}\.\d{1,3}\)?$')

def render(pdf, dpi=600):
    doc = fitz.open(pdf)
    return [Image.open(io.BytesIO(p.get_pixmap(matrix=fitz.Matrix(dpi/72, dpi/72)).tobytes("png"))) for p in doc]

def detect_symbols(img):
    """OpenCV检测带圈符号，返回中心点列表"""
    gray = np.array(img.convert('L'))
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
        out.append((x+cw/2, y+ch/2, x, y, cw, ch))
    # 去重
    out.sort(key=lambda c: (c[0], c[1]))
    dedup = []
    for c in out:
        if not any(abs(c[0]-d[0]) < d[4]*0.6 and abs(c[1]-d[1]) < d[5]*0.6 for d in dedup):
            dedup.append(c)
    return dedup

def ocr_texts(img):
    """子进程分块OCR，返回[(text, cx, cy, w, h)]（整页像素坐标）"""
    tmp_img = "../test_results/_ocr_input.png"
    tmp_out = "../test_results/_ocr_out.json"
    img.save(tmp_img)
    r = _sp.run([sys.executable, "ocr_worker.py", tmp_img, tmp_out],
                capture_output=True, timeout=600,
                encoding='utf-8', errors='ignore')
    if r.returncode != 0:
        print("[OCR子进程失败]", (r.stderr or '')[-300:])
        return []
    data = json.load(open(tmp_out, encoding='utf-8'))
    return [(d["text"], d["cx"], d["cy"], d["w"], d["h"]) for d in data]

READ_PROMPT = """这张小图截自工程图纸，中心有一个带圈数字符号及其紧邻的尺寸标注。请仔细放大辨认并逐字转写：
第1行：带圈数字（圆圈内的阿拉伯数字，如1、13）
第2行：紧邻的完整尺寸标注原文（含◇/VD等前缀、数值、上下公差，如"◇0.827 +0.02 -0.02"或"1.100±0.02"）
第3行：如果是形位公差框（▱平面度/平行度），写类型；否则写"普通尺寸"
看不清写"看不清"，禁止编造。"""

def read_pair(crop_img):
    buf = io.BytesIO(); crop_img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    r = client.chat.completions.create(model=MODEL, temperature=0.1, max_tokens=8000,
        messages=[{"role":"user","content":[{"type":"text","text":READ_PROMPT},
            {"type":"image_url","image_url":{"url":f"data:image/png;base64,{b64}"}}]}])
    return r.choices[0].message.content or ""

def parse_read(text):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    m = re.search(r'\d{1,2}', lines[0]) if lines else None
    if not m: return None
    seq = int(m.group())
    dim = lines[1] if len(lines) > 1 else ""
    return seq, dim

def fe(x, default=0.0):
    try: return float(str(x).replace('−','-').replace('+',''))
    except: return default

def run(pdf="../示例4-图纸.pdf"):
    pages = render(pdf)
    img = pages[0]
    t0 = time.time()
    symbols = detect_symbols(img)
    texts = ocr_texts(img)
    print(f"符号 {len(symbols)} 个, OCR文本 {len(texts)} 条 ({time.time()-t0:.0f}s)")

    # 尺寸型OCR文本（纯小数 或 VD…）
    dims = [t for t in texts if DIM_PAT.match(t[0]) or t[0].upper().startswith('VD')]
    print(f"尺寸型文本 {len(dims)} 条: {[d[0] for d in dims]}")

    # 空间配对：每个符号找最近尺寸文本（限半径）
    pairs = []
    used = set()
    for sx, sy, *_ in symbols:
        best, bd = None, 1e9
        for idx, (txt, cx, cy, tw, th) in enumerate(dims):
            d = ((sx-cx)**2 + (sy-cy)**2) ** 0.5
            if d < bd: bd, best = d, idx
        if best is not None and bd < 420:
            pairs.append((sx, sy, dims[best]))
    print(f"配对 {len(pairs)} 组")

    # 生成配对裁剪图（含符号+数值，3x放大）
    W, H = img.size
    crops = []
    for sx, sy, (txt, cx, cy, tw, th) in pairs:
        x0 = max(0, int(min(sx, cx)) - 260); x1 = min(W, int(max(sx, cx)) + 320)
        y0 = max(0, int(min(sy, cy)) - 200); y1 = min(H, int(max(sy, cy)) + 200)
        c = img.crop((x0, y0, x1, y1))
        c = c.resize((c.size[0]*3, c.size[1]*3), Image.LANCZOS)
        crops.append((c, txt))
    os.makedirs("../test_results/pairs", exist_ok=True)
    for i, (c, t) in enumerate(crops):
        c.save(f"../test_results/pairs/pair_{i:02d}_{t}.png".replace('|','_'))

    # 并发精读两轮
    results = defaultdict(list)
    jobs = [c for c in crops]*2
    with cf.ThreadPoolExecutor(4) as ex:
        for (c, txt), out in zip(jobs*1, ex.map(read_pair, jobs)):
            p = parse_read(out)
            if p: results[p[0]].append(p[1])

    final = {}
    for seq, ds in results.items():
        groups = defaultdict(int)
        for d in ds:
            if '看不清' not in d: groups[d] += 1
        if groups: final[seq] = max(groups.items(), key=lambda kv: kv[1])[0]

    print("\n===== 最终结果 =====")
    rec = val = 0
    for s in sorted(TRUTH):
        tv, tu, tl = TRUTH[s]
        g = final.get(s)
        if g is None:
            print(f"  {s}: ✗ 未召回"); continue
        rec += 1
        if 'VD' in tv:
            ok = 'VD' in g.upper()
        else:
            m = re.search(r'\d+\.?\d*', g)
            ok = m and abs(float(m.group()) - float(tv)) <= 0.0005
        val += ok
        print(f"  {s}: {'✓' if ok else '✗'} 提取={g} 真={tv}")
    print(f"\n召回: {rec}/13  数值准确: {val}/13  耗时{time.time()-t0:.0f}s")
    json.dump({str(k):v for k,v in final.items()}, open("../test_results/pair_最终结果.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    run()
