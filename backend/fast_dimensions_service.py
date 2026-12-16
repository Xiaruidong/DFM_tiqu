"""
超时问题实用解决方案 - 只提取尺寸数据API
这是专门针对复杂图纸（如示例4）的快速提取方案
"""
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import shutil
from pathlib import Path
import os
import time
from dotenv import load_dotenv
import json
from datetime import datetime

# 加载环境变量
load_dotenv()

from services.llm_client import DeepSeekClient

# 创建轻量级应用
app = FastAPI(title="快速尺寸提取API")

# CORS配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化服务
api_key = os.getenv("DEEPSEEK_API_KEY", "")
if not api_key:
    print("警告：未设置DEEPSEEK_API_KEY环境变量")

client = DeepSeekClient(api_key=api_key or "demo-key", base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

@app.post("/api/extract-dimensions-fast")
async def extract_dimensions_fast(file: UploadFile = File(...)):
    """
    快速只提取尺寸数据API - 专治超时问题

    特点：
    - 只提取尺寸数据（最关键的信息）
    - 单次AI调用
    - 预计60秒内完成
    - 适用于复杂图纸如示例4
    """
    temp_path = UPLOAD_DIR / f"upload_{int(time.time())}_{file.filename}"

    try:
        # 保存文件
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print(f"开始快速尺寸提取: {file.filename}")
        start_time = time.time()

        # 只提取尺寸数据的简化提示词
        dimension_only_prompt = """你是专业的工程图纸尺寸提取专家。请仔细分析这张图纸，只提取尺寸数据。

请按以下Markdown表格格式返回：
| 序号 | 尺寸 | 上公差 | 下公差 |
|------|------|--------|--------|
| 1 | 40 | +0.1 | -0.1 |
| 2 | 30.90° | | |

注意事项：
- 尺寸值必须是纯数值，不要提取符号或标签
- 序号使用阿拉伯数字：1、2、3、4、5等
- 优先从表格中提取数据
- 如果没有公差，留空
- 只提取表格中的实际数值尺寸

请仔细查看图纸，提取所有尺寸数据。"""

        # 转换PDF并获取第一页图片
        from pdf2image import convert_from_path
        images = convert_from_path(str(temp_path), dpi=150, fmt='png', paths_only=True)

        if not images:
            raise HTTPException(status_code=400, detail="PDF转换失败")

        # 只处理第一页
        image_path = images[0]  # paths_only模式返回的是路径字符串

        # 编码图片
        import base64
        with open(image_path, "rb") as img_file:
            base64_image = base64.b64encode(img_file.read()).decode('utf-8')

        mime_type = "image/jpeg"

        print("开始AI调用（只提取尺寸数据）...")

        # 调用AI（单次调用，max_tokens=2000）
        response = client._call_deepseek_vision(
            base64_image,
            mime_type,
            dimension_only_prompt,
            max_tokens=2000  # 只需要少量token
        )

        # 解析尺寸数据
        import re
        dimension_rows = []

        # 解析表格数据
        table_pattern = r'\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|'
        matches = re.findall(table_pattern, response)

        for match in matches:
            seq_num = int(match[0])
            dimension_str = match[1].strip()
            upper_tol = match[2].strip() if len(match) > 2 else ""
            lower_tol = match[3].strip() if len(match) > 3 else ""

            # 解析尺寸数值
            dim_value = 0
            unit = "mm"

            # 提取数值
            value_match = re.search(r'([0-9.]+)', dimension_str)
            if value_match:
                dim_value = float(value_match.group(1))

                # 检测单位
                if '°' in dimension_str or '度' in dimension_str:
                    unit = '°'
                elif '⌀' in dimension_str or 'Φ' in dimension_str or 'φ' in dimension_str:
                    unit = 'mm'  # 直径默认mm

            dimension_rows.append({
                "序号": seq_num,
                "尺寸标准": {
                    "value": dim_value,
                    "unit": unit,
                    "type": "linear"
                },
                "上公差": upper_tol if upper_tol else 0,
                "下公差": lower_tol if lower_tol else 0,
                "is_critical": False
            })

        elapsed_time = time.time() - start_time

        print(f"快速提取完成: {len(dimension_rows)}行尺寸数据, 耗时{elapsed_time:.1f}秒")

        # 返回结果
        result = {
            "metadata": {
                "document_type": "工程图纸（快速尺寸提取）",
                "extraction_timestamp": datetime.now().isoformat(),
                "extraction_time": elapsed_time,
                "source_type": "dimensions_only_fast"
            },
            "dimensions": {
                "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                "rows": dimension_rows
            }
        }

        return JSONResponse(content=result)

    except Exception as e:
        print(f"快速提取失败: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"快速提取失败: {str(e)}")

    finally:
        # 清理临时文件
        if temp_path.exists():
            temp_path.unlink()
            # 清理转换的图片
            import glob
            for img_file in glob.glob(str(UPLOAD_DIR / "pdf_conversion_*.png")):
                try:
                    os.remove(img_file)
                except:
                    pass

@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy", "service": "fast-dimensions-api"}

if __name__ == "__main__":
    import uvicorn
    # 使用不同的端口避免冲突
    uvicorn.run(app, host="0.0.0.0", port=8001)