"""示例4 HD增强提取验收测试：多轮运行，统计召回率与数值/公差准确率"""
import json, time, sys
from dotenv import load_dotenv
load_dotenv()
import os
from services.llm_client import DeepSeekClient

# 标准答案：序号 -> (数值文本, 上公差, 下公差)；数值文本用于宽松比对
TRUTH = {
    1: ("1.100", 0.02, -0.02),
    2: ("VD I 15 10", None, None),
    3: ("2.060", 0.04, -0.02),
    4: ("0.600", 0.03, -0.01),
    5: ("0.830", 0.02, -0.02),
    6: ("0.146", 0.02, -0.02),
    7: ("0.827", 0.02, -0.02),
    8: ("0.500", 0, 0),
    9: ("1.500", 0, 0),
    10: ("0.03", None, None),   # 平面度
    11: ("0.03", None, None),   # 平面度
    12: ("0.03", None, None),   # 平行度
    13: ("1.1", 0.02, -0.02),
}

def num_eq(a, b, tol=0.001):
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False

def evaluate(rows):
    got = {r["序号"]: r for r in rows}
    rec = sum(1 for s in TRUTH if s in got)
    val_ok = tol_ok = tol_total = 0
    detail = []
    for s, (tv, tu, tl) in TRUTH.items():
        r = got.get(s)
        if not r:
            detail.append(f"  {s}: ✗ 未召回")
            continue
        v = r["尺寸标准"].get("value")
        if "VD" in tv:
            ok = isinstance(v, str) and "VD" in v.upper()
        else:
            ok = isinstance(v, (int, float)) and abs(float(v) - float(tv)) <= 0.0005
        val_ok += ok
        if tu is not None:
            tol_total += 1
            gu, gl = r.get("上公差"), r.get("下公差")
            tol_ok += (num_eq(gu, tu) and num_eq(gl, tl))
        detail.append(f"  {s}: {'✓' if ok else '✗'} 提取={v} ({r.get('上公差')}/{r.get('下公差')}) 真={tv} ({tu}/{tl})" + (" [低置信]" if r.get('ocr_verified') is False else ""))
    return rec, val_ok, tol_ok, tol_total, detail

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
client = DeepSeekClient(os.getenv("DEEPSEEK_API_KEY"))

total = {"rec": 0, "val": 0, "tol": 0, "toln": 0}
for i in range(ROUNDS):
    t0 = time.time()
    rows = client._extract_dimensions_hd("../示例4-图纸.pdf")
    dt = time.time() - t0
    rec, val, tol, toln, detail = evaluate(rows)
    total["rec"] += rec; total["val"] += val; total["tol"] += tol; total["toln"] += toln
    print(f"\n===== 第{i+1}轮 ({dt:.0f}s) =====")
    print(f"召回: {rec}/13  数值正确: {val}/13  公差正确: {tol}/{toln}")
    print("\n".join(detail))
    json.dump([{k: v for k, v in r.items() if not str(k).startswith('_')} for r in rows],
              open(f"../test_results/示例4_验收_第{i+1}轮.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print(f"\n===== {ROUNDS}轮汇总 =====")
print(f"平均召回: {total['rec']/ROUNDS:.1f}/13 ({total['rec']/ROUNDS/13*100:.0f}%)")
print(f"平均数值准确: {total['val']/ROUNDS:.1f}/13 ({total['val']/ROUNDS/13*100:.0f}%)")
print(f"平均公差准确: {total['tol']}/{total['toln']} ({(total['tol']/total['toln']*100 if total['toln'] else 0):.0f}%)")
