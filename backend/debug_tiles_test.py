"""调试实验：300DPI + 切片，验证能否正确读出示例4的带圈序号尺寸"""
import os, base64, sys
from dotenv import load_dotenv
load_dotenv()
from openai import OpenAI
from pdf2image import convert_from_path
from PIL import Image

client = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
MODEL = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

pdf = "../示例4-图纸.pdf"
img = convert_from_path(pdf, dpi=300)[0]
W, H = img.size
print("300dpi size:", img.size)

# 2x2 重叠切片（各含20%重叠）
ov_w, ov_h = int(W*0.2), int(H*0.2)
tiles = [
    ("左上", (0, 0, W//2+ov_w, H//2+ov_h)),
    ("右上", (W//2-ov_w, 0, W, H//2+ov_h)),
    ("左下", (0, H//2-ov_h, W//2+ov_w, H)),
    ("右下", (W//2-ov_w, H//2-ov_h, W, H)),
]

prompt = """这是一张工程图纸的局部放大图。请逐字转写图中所有带圈数字序号（①②③…⑬）的尺寸标注：
每行输出：序号 | 尺寸数值(含单位) | 上公差 | 下公差。
注意：尺寸多为1~2mm的小数（如1.100、2.060），公差为±0.0x级别。看不清的标注请标"看不清"，绝对不要猜测或编造数字。另外如有平面度/平行度等形位公差也一并列出。只输出转写结果，不要解释。"""

for name, box in tiles:
    tile = img.crop(box)
    tile.save(f"debug_tile_{name}.png")
    b64 = base64.b64encode(open(f"debug_tile_{name}.png","rb").read()).decode()
    r = client.chat.completions.create(model=MODEL, temperature=0.1, max_tokens=3000,
        messages=[{"role":"user","content":[{"type":"text","text":f"[{name}区域]\n"+prompt},
            {"type":"image_url","image_url":{"url":f"data:image/png;base64,{b64}"}}]}])
    print(f"\n===== {name} =====")
    print(r.choices[0].message.content)
