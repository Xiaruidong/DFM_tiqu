"""两步法验收测试：符号检测 → 裁剪分批解析 → 与标准答案比对"""
import os, sys, json, time, base64
from collections import defaultdict
from dotenv import load_dotenv
load_dotenv()
from openai import OpenAI
import concurrent.futures as cf
from services.callout_detector import detect_pdf

client = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
MODEL = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

PROMPT = """这张小图截自工程图纸，中心附近有一个带圈数字符号（①②…或□◇等几何符号）。请判断：
1. 如果中心符号是带圈数字（圆圈里有阿拉伯数字），输出：序号|尺寸数值|上公差|下公差|备注
   - 尺寸数值是紧邻该符号的标注（通常在符号旁边，可能是 1.100、0.827 这类小数，也可能带◇/VD等前缀）
   - 平面度▱/平行度框也算：数值列写0.03这类公差值，备注写类型
2. 如果中心符号不是带圈数字（比如菱形◇、方块、基准符号），只输出：跳过
3. 看不清的数字写"看不清"，禁止编造。只输出结果，不要解释。"""

TRUTH = {1:("1.100",0.02,-0.02),2:("VD I 15 10",None,None),3:("2.060",0.04,-0.02),4:("0.600",0.03,-0.01),
         5:("0.830",0.02,-0.02),6:("0.146",0.02,-0.02),7:("0.827",0.02,-0.02),8:("0.500",0,0),9:("1.500",0,0),
         10:("0.03",None,None),11:("0.03",None,None),12:("0.03",None,None),13:("1.1",0.02,-0.02)}

def parse_crop(path):
    b64 = base64.b64encode(open(path, "rb").read()).decode()
    r = client.chat.completions.create(model=MODEL, temperature=0.1, max_tokens=8000,
        messages=[{"role":"user","content":[{"type":"text","text":PROMPT},
            {"type":"image_url","image_url":{"url":f"data:image/png;base64,{b64}"}}]}])
    return path, r.choices[0].message.content or ""

def parse_rows(text):
    """解析'序号|数值|公差'行"""
    rows = []
    circled = {'①':1,'②':2,'③':3,'④':4,'⑤':5,'⑥':6,'⑦':7,'⑧':8,'⑨':9,'⑩':10,'⑪':11,'⑫':12,'⑬':13,'⑭':14,'⑮':15}
    import re
    for line in (text or "").splitlines():
        if '|' not in line or '跳过' in line:
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        head = cells[0].rstrip('.').lstrip('*')
        seq = None
        if head in circled: seq = circled[head]
        elif head.isdigit(): seq = int(head)
        elif head[:1] in circled and head[1:].replace('.','').isdigit(): seq = circled[head[0]]
        if seq is None or len(cells) < 2:
            continue
        rows.append((seq, cells[1], cells[2] if len(cells)>2 else "", cells[3] if len(cells)>3 else "", cells[4] if len(cells)>4 else ""))
    return rows

def run(pdf="../示例4-图纸.pdf", rounds=2):
    import shutil
    out = "../test_results/callouts_run"
    if os.path.exists(out): shutil.rmtree(out)
    annotated, crops = detect_pdf(pdf, out)
    print(f"裁剪 {len(crops)} 片，解析 {rounds} 轮...")
    votes = defaultdict(list)
    t0 = time.time()
    jobs = [(p, r) for r in range(rounds) for p in crops]
    with cf.ThreadPoolExecutor(4) as ex:
        for path, text in ex.map(lambda j: parse_crop(j[0]), jobs):
            for row in parse_rows(text):
                votes[row[0]].append(row)
    print(f"解析完成 {time.time()-t0:.0f}s，候选序号数: {len(votes)}")

    # 投票：每个序号取(值,公差)出现最多的
    final = {}
    for seq, cands in votes.items():
        groups = defaultdict(int)
        for s, v, tu, tl, note in cands:
            if '看不清' in v: continue
            groups[(v, tu, tl)] += 1
        if groups:
            (v, tu, tl), _ = max(groups.items(), key=lambda kv: kv[1])
            final[seq] = (v, tu, tl)

    print("\n===== 最终结果 =====")
    def fe(x, default=0.0):
        try: return float(str(x).replace('−','-').replace('＋','+').replace('+','').replace(' ',''))
        except: return default
    rec = val = tol = toln = 0
    for s in sorted(TRUTH):
        tv, tu, tl = TRUTH[s]
        g = final.get(s)
        if g is None:
            print(f"  {s}: ✗ 未召回"); continue
        rec += 1
        v = g[0]
        if 'VD' in tv:
            ok = 'VD' in str(v).upper()
        else:
            ok = abs(fe(v, -99) - float(tv)) <= 0.0005
        val += ok
        mark = '✓' if ok else '✗'
        extra = ""
        if tu is not None:
            toln += 1
            tok = (abs(fe(g[1],-99) - tu) <= 0.0005) and (abs(fe(g[2],99) - tl) <= 0.0005)
            tol += tok
            extra = f" 公差{g[1]}/{g[2]}{'✓' if tok else '✗'}"
        print(f"  {s}: {mark} 提取={v} 真={tv}{extra}")
    print(f"\n召回: {rec}/13  数值准确: {val}/13  公差准确: {tol}/{toln}")
    json.dump({str(k): v for k, v in final.items()}, open("../test_results/callout_最终结果.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    run(rounds=int(sys.argv[1]) if len(sys.argv) > 1 else 2)
