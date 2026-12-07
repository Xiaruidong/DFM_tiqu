"""调试实验2：600DPI 3x3重叠切片提取尺寸标注，验证与标准答案的吻合度"""
import os, base64, re
from dotenv import load_dotenv
load_dotenv()
from openai import OpenAI
from pdf2image import convert_from_path
from PIL import Image
import concurrent.futures as cf

client = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
MODEL = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

PROMPT = """这是工程图纸的局部放大图。请逐字转写图中带圈数字序号(①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬)紧邻的尺寸标注。
每行输出：序号 | 尺寸数值 | 上公差 | 下公差
规则：
1. 尺寸数值通常是1mm左右的小数（如1.100、2.060、0.830），注意完整的小数位数。
2. ◇符号表示重点尺寸，请一并注明。
3. 平面度/平行度等形位公差框（0.03等）也要输出，类型注明。
4. 看不清的必须写"看不清"，绝对禁止猜测或编造数字。
5. 只输出本图中确实可见的序号。"""

def ask(img, tag):
    buf = img.tobytes()
    import io
    b = io.BytesIO(); img.save(b, format="PNG")
    b64 = base64.b64encode(b.getvalue()).decode()
    r = client.chat.completions.create(model=MODEL, temperature=0.1, max_tokens=2000,
        messages=[{"role":"user","content":[{"type":"text","text":f"[区域{tag}]\n"+PROMPT},
            {"type":"image_url","image_url":{"url":f"data:image/png;base64,{b64}"}}]}])
    return r.choices[0].message.content

img = convert_from_path("../示例4-图纸.pdf", dpi=600)[0]
W,H = img.size
print("600dpi:", img.size)
N=3; ov=0.15
tiles=[]
for i in range(N):
    for j in range(N):
        x0=max(0,int(W*i/N - W*ov/N)); x1=min(W,int(W*(i+1)/N + W*ov/n if False else W*(i+1)/N + W*ov))
        y0=max(0,int(H*j/N - H*ov)); y1=min(H,int(H*(j+1)/N + H*ov))
        t=img.crop((x0,y0,x1,y1))
        # 控制在约3500px内
        scale=3500/max(t.size)
        if scale<1: t=t.resize((int(t.size[0]*scale),int(t.size[1]*scale)), Image.LANCZOS)
        tiles.append((f"{i}-{j}",t))

results={}
with cf.ThreadPoolExecutor(4) as ex:
    futs={ex.submit(ask,t,tag):tag for tag,t in tiles}
    for f in cf.as_completed(futs):
        tag=futs[f]
        try: results[tag]=f.result()
        except Exception as e: results[tag]=f"ERR {e}"

for tag in sorted(results):
    print(f"\n===== 区域{tag} =====")
    print(results[tag])
