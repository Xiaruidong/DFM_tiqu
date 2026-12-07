"""独立OCR子进程worker（RapidOCR/onnxruntime实现，替代段错误的paddle）：
对图片分块OCR，输出JSON [(text, cx, cy, w, h, score)]，坐标为整页像素。"""
import sys, json
from PIL import Image

def main(img_path, out_json):
    from rapidocr_onnxruntime import RapidOCR
    ocr = RapidOCR()
    img = Image.open(img_path).convert('RGB')
    W, H = img.size; TS = 3200
    nx, ny = max(1,(W+TS-1)//TS), max(1,(H+TS-1)//TS)
    out = []
    import numpy as np
    for i in range(nx):
        for j in range(ny):
            x0, y0 = int(W*i/nx), int(H*j/ny)
            x1, y1 = int(W*(i+1)/nx), int(H*(j+1)/ny)
            tile = img.crop((x0, y0, x1, y1))
            s = 1.0
            if max(tile.size) > 4000:
                s = 3800/max(tile.size)
                tile = tile.resize((int(tile.size[0]*s), int(tile.size[1]*s)), Image.LANCZOS)
            tmp_tile = out_json + f".tile_{i}_{j}.png"
            tile.save(tmp_tile)
            res, _ = ocr(tmp_tile)
            for box, txt, score in (res or []):
                xs=[p[0] for p in box]; ys=[p[1] for p in box]
                out.append({
                    "text": txt.replace(' ',''),
                    "cx": (min(xs)+max(xs))/2/s+x0, "cy": (min(ys)+max(ys))/2/s+y0,
                    "w": (max(xs)-min(xs))/s, "h": (max(ys)-min(ys))/s,
                    "score": float(score)})
    json.dump(out, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False)
    print(f"OCR完成: {len(out)} 条")

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
