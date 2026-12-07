"""带圈序号符号检测器（小猿拍题式两步法的第一步）：
用OpenCV在工程图纸中检测①②等带圈数字符号，输出：
1. 原图上用灰色框标记所有符号位置的标注图
2. 以每个符号为中心的裁剪区域（供第二步分批送大模型解析）
"""
import io
import os
import tempfile
import numpy as np
import cv2
import fitz
from PIL import Image


def render_pages(pdf_or_image_path: str, dpi: int = 600):
    """渲染为600dpi PIL图列表（PDF按页）"""
    if pdf_or_image_path.lower().endswith('.pdf'):
        doc = fitz.open(pdf_or_image_path)
        pages = []
        for page in doc:
            pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72))
            pages.append(Image.open(io.BytesIO(pix.tobytes("png"))))
        return pages
    return [Image.open(pdf_or_image_path)]


def detect_callouts(img: Image.Image, debug: bool = False):
    """在单页图上检测带圈数字符号。
    返回: [(cx, cy, r, bbox)] 列表，坐标为像素。bbox=(x0,y0,x1,y1)符号外接框。
    """
    gray = np.array(img.convert('L'))
    # 二值化（图纸线条为深色）
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                   cv2.THRESH_BINARY_INV, 31, 10)
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    H, W = gray.shape
    h, w = gray.shape
    candidates = []
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        area = cv2.contourArea(cnt)
        per = cv2.arcLength(cnt, True)
        if per == 0:
            continue
        circularity = 4 * np.pi * area / (per * per)
        # 带圈序号：小圆形轮廓，宽高接近，尺寸与图纸幅面成比例
        size_min, size_max = h * 0.004, h * 0.02
        if not (size_min <= cw <= size_max and size_min <= ch <= size_max):
            continue
        if not (0.75 <= cw / max(ch, 1) <= 1.33):
            continue
        if circularity < 0.55:
            continue
        # 圈内必须有内容（数字笔画），圈外圈对比：内区像素密度>0
        inner = binary[y + ch // 4: y + 3 * ch // 4, x + cw // 4: x + 3 * cw // 4]
        if inner.size == 0 or inner.mean() < 8:
            continue
        candidates.append((x, y, cw, ch, circularity))

    # 去重：同位置的嵌套/重复轮廓只留一个（按中心点聚类）
    candidates.sort(key=lambda c: (c[0], c[1]))
    dedup = []
    for c in candidates:
        cx, cy = c[0] + c[2] / 2, c[1] + c[3] / 2
        dup = False
        for d in dedup:
            dx, dy = d[0] + d[2] / 2, d[1] + d[3] / 2
            if abs(cx - dx) < d[2] * 0.6 and abs(cy - dy) < d[3] * 0.6:
                dup = True
                break
        if not dup:
            dedup.append(c)

    results = []
    for x, y, cw, ch, circ in dedup:
        cx, cy = x + cw / 2, y + ch / 2
        r = max(cw, ch) / 2
        results.append((int(cx), int(cy), int(r), (x, y, x + cw, y + ch)))
    if debug:
        print(f"[detect] 轮廓总数={len(contours)} 圆形候选={len(candidates)} 去重后={len(results)}")
    return results


def annotate_and_crop(img: Image.Image, callouts, out_dir: str, page_idx: int = 0,
                      crop_w: int = 520, crop_h: int = 340):
    """在原图上用灰色框标注符号，并裁剪每个符号周边区域。
    返回 (标注图路径, 裁剪路径列表)"""
    draw_img = img.convert('RGB').copy()
    arr = np.array(draw_img)
    crop_paths = []
    W, H = img.size
    for i, (cx, cy, r, bbox) in enumerate(callouts):
        x0, y0, x1, y1 = bbox
        # 灰色半透明填充 + 灰色边框标记符号
        overlay = arr.copy()
        cv2.rectangle(overlay, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (128, 128, 128), -1)
        arr = cv2.addWeighted(overlay, 0.45, arr, 0.55, 0)
        cv2.rectangle(arr, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (96, 96, 96), 2)
        # 裁剪周边区域（含序号+紧邻尺寸标注）
        cx0 = max(0, cx - crop_w // 2); cy0 = max(0, cy - crop_h // 2)
        cx1 = min(W, cx + crop_w // 2); cy1 = min(H, cy + crop_h // 2)
        crop = img.crop((cx0, cy0, cx1, cy1))
        # 放大2倍便于模型阅读
        crop = crop.resize((crop.size[0] * 2, crop.size[1] * 2), Image.LANCZOS)
        p = os.path.join(out_dir, f"callout_p{page_idx}_{i:02d}.png")
        crop.save(p)
        crop_paths.append(p)
    annotated = os.path.join(out_dir, f"annotated_p{page_idx}.png")
    Image.fromarray(arr).save(annotated)
    return annotated, crop_paths


def detect_pdf(pdf_path: str, out_dir: str = None, dpi: int = 600):
    """完整流程：检测所有页的带圈符号，输出标注图和裁剪列表"""
    if out_dir is None:
        out_dir = tempfile.mkdtemp(prefix="callouts_")
    os.makedirs(out_dir, exist_ok=True)
    pages = render_pages(pdf_path, dpi)
    all_crops, annotated_paths = [], []
    for idx, page in enumerate(pages):
        callouts = detect_callouts(page, debug=True)
        annotated, crops = annotate_and_crop(page, callouts, out_dir, idx)
        print(f"[detect] 第{idx+1}页: 检测到 {len(callouts)} 个带圈符号")
        annotated_paths.append(annotated)
        all_crops.extend(crops)
    return annotated_paths, all_crops


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else "../示例4-图纸.pdf"
    out = sys.argv[2] if len(sys.argv) > 2 else "../test_results/callouts_ex4"
    import shutil
    if os.path.exists(out):
        shutil.rmtree(out)
    annotated, crops = detect_pdf(src, out)
    print("标注图:", annotated)
    print("裁剪数:", len(crops))
