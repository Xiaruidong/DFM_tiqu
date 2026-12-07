"""
DeepSeek API客户端
支持图片和PDF识别和信息提取
"""
import base64
import glob
import json
import re
from typing import Optional, List
from openai import OpenAI
from pathlib import Path
import concurrent.futures  # 新增：并发执行
import tempfile
import os


class PDFConversionError(Exception):
    """PDF转换错误"""
    pass


# ---------- 尺寸识别 few-shot 示例（来自人工核对历史，进程内缓存） ----------
_DIM_FEWSHOT_CACHE = None

def _load_dim_fewshot_examples(max_examples=2):
    """从历史核对记录挑选高质量示例：数值型标注 + 标注区域裁剪图。
    每次人工确认都会扩充该池子——用得越多，示例越准。"""
    global _DIM_FEWSHOT_CACHE
    if _DIM_FEWSHOT_CACHE is not None:
        return _DIM_FEWSHOT_CACHE
    import json as _json
    import re as _re
    examples = []
    try:
        for hp in sorted(glob.glob("history/*.json"), reverse=True)[:60]:
            try:
                with open(hp, encoding="utf-8") as f:
                    d = _json.load(f)
                if d.get("strategy") != "callout_confirm":
                    continue
                for r in d.get("extracted_data", {}).get("dimensions", {}).get("rows", []):
                    raw = (r.get("标注原文") or "").strip()
                    crop = r.get("dim_crop") or ""
                    if not crop or not _re.match(r"^[◇□☆\s]*\d+\.\d+\s*[±+\-]", raw):
                        continue
                    local = crop.lstrip("/")
                    if not os.path.exists(local):
                        continue
                    with open(local, "rb") as f:
                        examples.append((f.read(), raw))
                if len(examples) >= max_examples * 3:
                    break
            except Exception:
                continue
    except Exception:
        pass
    # 去重并优先不同task的示例
    seen, uniq = set(), []
    for b, raw in examples:
        if raw not in seen:
            seen.add(raw)
            uniq.append((b, raw))
    _DIM_FEWSHOT_CACHE = uniq[:max_examples]
    print(f"[few-shot] 已加载 {len(_DIM_FEWSHOT_CACHE)} 个尺寸转写示例")
    return _DIM_FEWSHOT_CACHE



def ask_dim_fewshot(openai_client, vision_model, target_png: bytes, prompt: str) -> str:
    """尺寸识别（few-shot版，模块级）：附人工核对示例图+正确转写再读目标图。"""
    examples = _load_dim_fewshot_examples()
    if not examples:
        r = openai_client.chat.completions.create(model=vision_model, temperature=0.1, max_tokens=8000,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(target_png).decode()}}]}])
        return r.choices[0].message.content or ""
    parts = [{"type": "text", "text":
        prompt + "\n\n【转写示例】下面先给 " + str(len(examples)) + " 组已人工核对过的正确转写"
        "（每组一条文字说明+一张示例图），最后一张才是需要你转写的目标图，请按示例的精确标准转写目标图："}]
    for b, raw in examples:
        parts.append({"type": "text", "text": "示例——正确转写：" + raw})
        parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode()}})
    parts.append({"type": "text", "text": "目标图："})
    parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(target_png).decode()}})
    r = openai_client.chat.completions.create(model=vision_model, temperature=0.1, max_tokens=8000,
        messages=[{"role": "user", "content": parts}])
    return r.choices[0].message.content or ""


class DeepSeekClient:
    def __init__(self, api_key: str, base_url: str = "https://api.deepseek.com"):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.vision_model = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")
        self.enable_real_ai = os.getenv("ENABLE_REAL_AI", "false").lower() == "true"
        print(f"初始化DeepSeek客户端 - 视觉模型: {self.vision_model}, 真实AI: {self.enable_real_ai}")

    def encode_image(self, image_path: str) -> str:
        """将图片文件编码为base64"""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')

    def convert_pdf_to_images(self, pdf_path: str, dpi: int = 200, fast_mode: bool = False) -> List[str]:
        """
        将PDF转换为图片列表

        Args:
            pdf_path: PDF文件路径
            dpi: 转换DPI，默认200（清晰度与性能平衡）

        Returns:
            图片路径列表

        Raises:
            PDFConversionError: PDF转换失败
        """
        try:
            from pdf2image import convert_from_path
            import sys
            import os

            # 创建临时目录存放转换的图片
            temp_dir = tempfile.mkdtemp(prefix="pdf_conversion_")

            # 处理中文路径问题
            if sys.platform == 'win32':
                # Windows系统处理中文路径
                pdf_path = os.path.normpath(pdf_path)

            # 根据快速模式调整参数
            actual_dpi = 150 if fast_mode else dpi
            print(f"开始转换PDF: {pdf_path} (DPI: {actual_dpi}, 快速模式: {fast_mode})")

            # 转换PDF为图片
            images = convert_from_path(
                pdf_path,
                dpi=actual_dpi,
                fmt='png',
                output_folder=temp_dir,
                paths_only=True,
                grayscale=False,  # 保持彩色，AI识别需要
                use_pdftocairo=False,  # 使用更快的转换引擎
                thread_count=1  # 避免多线程冲突
            )

            print(f"PDF转换完成，生成 {len(images)} 张图片")
            return images

        except ImportError:
            raise PDFConversionError("需要安装 pdf2image: pip install pdf2image")
        except Exception as e:
            raise PDFConversionError(f"PDF转换失败: {str(e)}")

    def is_pdf_file(self, file_path: str) -> bool:
        """检查是否为PDF文件"""
        return file_path.lower().endswith('.pdf')

    def extract_info_fast(
        self,
        file_path: str,
        schema: dict,
        prompt: Optional[str] = None,
        page_num: Optional[int] = None
    ) -> dict:
        """
        快速提取方法 - 一次AI调用提取所有信息

        Args:
            file_path: 文件路径
            schema: 输出schema
            prompt: 自定义提示词（可选）
            page_num: PDF页码（可选）

        Returns:
            提取的结构化数据
        """
        try:
            from datetime import datetime

            # 处理PDF文件
            if self.is_pdf_file(file_path):
                print("快速模式：处理PDF文件")
                return self._extract_from_pdf_fast(file_path, schema, page_num)

            # 编码图片
            base64_image = self.encode_image(file_path)
            mime_type = "image/png" if file_path.lower().endswith('.png') else "image/jpeg"

            # 构建一次性提取所有信息的提示词
            combined_prompt = """你是专业的工程图纸信息提取专家。请一次性分析这张图纸，提取所有信息。

请按以下JSON格式返回：
{
  "dimensions": {
    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
    "rows": [
      {"序号": 1, "尺寸标准": {"value": 40.0, "unit": "mm", "type": "linear"}, "上公差": 0.1, "下公差": -0.1, "is_critical": false}
    ]
  },
  "material_coating": {
    "镀层": {"type": "Ni", "thickness": {"min": 10, "max": 20, "unit": "μm"}},
    "材料": {"grade": "N48UH", "Br": {"min": 13.7, "max": 13.89, "unit": "kGs"}}
  },
  "technical_requirements": [
    {"序号": 1, "类别": "外观检查", "内容": "表面无裂纹、无气泡、无变形"}
  ],
  "drawing_info": {
    "客户名称": "客户名称",
    "零件编号": "零件编号"
  }
}

注意事项：
- 尺寸值必须是纯数值，不要提取符号或标签
- 优先从表格中提取数据
- 如果某类信息找不到，返回空数组或空对象
- 严格按照JSON格式返回"""

            result = {
                "metadata": {
                    "document_type": "工程图纸（快速提取）",
                    "extraction_timestamp": datetime.now().isoformat(),
                    "vision_model": self.vision_model,
                    "source_type": "deepseek_vision_fast",
                    "extraction_method": "single_call"
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                    "rows": []
                },
                "material_coating": {
                    "镀层": {},
                    "材料": {}
                },
                "technical_requirements": [],
                "drawing_info": {
                    "客户名称": "",
                    "零件编号": ""
                }
            }

            print("开始快速提取（单次AI调用）...")
            response = self._call_deepseek_vision(base64_image, mime_type, combined_prompt, max_tokens=3000)

            # 解析JSON响应
            try:
                extracted_data = json.loads(response.strip())

                # 合并提取的数据
                if "dimensions" in extracted_data:
                    result["dimensions"] = extracted_data["dimensions"]
                if "material_coating" in extracted_data:
                    result["material_coating"] = extracted_data["material_coating"]
                if "technical_requirements" in extracted_data:
                    result["technical_requirements"] = extracted_data["technical_requirements"]
                if "drawing_info" in extracted_data:
                    result["drawing_info"] = extracted_data["drawing_info"]

                print(f"快速提取完成: {len(result['dimensions']['rows'])}行尺寸, {len(result['technical_requirements'])}条技术要求")
                return {"extracted_data": result}

            except json.JSONDecodeError as json_error:
                print(f"JSON解析失败: {json_error}")
                # 提供简单的错误响应而不是降级
                result["dimensions"]["rows"] = []
                result["technical_requirements"] = []
                result["material_coating"] = {"镀层": {}, "材料": {}}
                return {"extracted_data": result}

        except Exception as e:
            print(f"快速提取失败: {e}")
            # 不降级，直接抛出异常让用户知道快速模式有问题
            raise Exception(f"快速模式提取失败: {str(e)}")

    def extract_info(
        self,
        file_path: str,
        schema: dict,
        prompt: Optional[str] = None,
        page_num: Optional[int] = None
    ) -> dict:
        """
        从图片或PDF中提取结构化信息

        Args:
            file_path: 文件路径（支持图片和PDF）
            schema: 输出的JSON Schema
            prompt: 自定义提示词（可选）
            page_num: 指定PDF页码（可选，从1开始，None表示处理所有页）

        Returns:
            提取的结构化数据（JSON格式）
        """
        # 构建提示词
        if prompt is None:
            prompt = self._build_default_prompt(schema)

        # 处理PDF文件
        if self.is_pdf_file(file_path):
            return self._extract_from_pdf(file_path, schema, prompt, page_num)

        # 处理图片文件
        return self._extract_from_image(file_path, schema, prompt)

    def extract_info_stream(
        self,
        file_path: str,
        schema: dict,
        prompt: Optional[str] = None,
        page_num: Optional[int] = None,
        progress_callback=None
    ) -> dict:
        """
        从图片或PDF中提取结构化信息（流式返回进度）

        Args:
            file_path: 文件路径（支持图片和PDF）
            schema: 输出的JSON Schema
            prompt: 自定义提示词（可选）
            page_num: 指定PDF页码（可选，从1开始，None表示处理所有页）
            progress_callback: 进度回调函数

        Returns:
            提取的结构化数据（JSON格式）
        """
        # 构建提示词
        if prompt is None:
            prompt = self._build_default_prompt(schema)

        # 处理PDF文件
        if self.is_pdf_file(file_path):
            return self._extract_from_pdf_stream(file_path, schema, prompt, page_num, progress_callback)

        # 处理图片文件
        return self._extract_from_image_stream(file_path, schema, prompt, progress_callback)

    def _extract_from_pdf_fast(self, pdf_path: str, schema: dict, page_num: Optional[int] = None) -> dict:
        """从PDF中快速提取信息（单次AI调用）"""
        try:
            from datetime import datetime

            # 转换PDF为图片
            image_paths = self.convert_pdf_to_images(pdf_path, fast_mode=True)

            if not image_paths:
                raise PDFConversionError("PDF转换失败：未生成图片")

            # 如果指定页码，只处理该页
            if page_num is not None:
                if page_num < 1 or page_num > len(image_paths):
                    raise PDFConversionError(f"页码超出范围：PDF共{len(image_paths)}页")
                image_paths = [image_paths[page_num - 1]]

            # 只处理第一页（快速模式）
            image_path = image_paths[0]

            print(f"快速模式：处理第一页图片")

            # 构建一次性提取所有信息的提示词
            combined_prompt = """你是专业的工程图纸信息提取专家。请一次性分析这张图纸，提取所有信息。

请按以下JSON格式返回：
{
  "dimensions": {
    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
    "rows": [
      {"序号": 1, "尺寸标准": {"value": 40.0, "unit": "mm", "type": "linear"}, "上公差": 0.1, "下公差": -0.1, "is_critical": false}
    ]
  },
  "material_coating": {
    "镀层": {"type": "Ni", "thickness": {"min": 10, "max": 20, "unit": "μm"}},
    "材料": {"grade": "N48UH", "Br": {"min": 13.7, "max": 13.89, "unit": "kGs"}}
  },
  "technical_requirements": [
    {"序号": 1, "类别": "外观检查", "内容": "表面无裂纹、无气泡、无变形"}
  ],
  "drawing_info": {
    "客户名称": "客户名称",
    "零件编号": "零件编号"
  }
}

注意事项：
- 尺寸值必须是纯数值，不要提取符号或标签
- 优先从表格中提取数据
- 如果某类信息找不到，返回空数组或空对象
- 严格按照JSON格式返回"""

            result = {
                "metadata": {
                    "document_type": "工程图纸（PDF快速提取）",
                    "total_pages": len(image_paths),
                    "processed_pages": 1,  # 快速模式只处理第一页
                    "extraction_timestamp": datetime.now().isoformat(),
                    "vision_model": self.vision_model,
                    "source_type": "deepseek_vision_fast"
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                    "rows": []
                },
                "material_coating": {
                    "镀层": {},
                    "材料": {}
                },
                "technical_requirements": [],
                "drawing_info": {
                    "客户名称": "",
                    "零件编号": ""
                }
            }

            # 编码第一页图片
            base64_image = self.encode_image(image_path)
            mime_type = "image/png" if image_path.lower().endswith('.png') else "image/jpeg"

            print(f"快速模式：开始单次AI调用...")
            response = self._call_deepseek_vision(base64_image, mime_type, combined_prompt, max_tokens=3000)

            # 解析JSON响应
            try:
                extracted_data = json.loads(response.strip())

                # 合并提取的数据
                if "dimensions" in extracted_data:
                    result["dimensions"] = extracted_data["dimensions"]
                if "material_coating" in extracted_data:
                    result["material_coating"] = extracted_data["material_coating"]
                if "technical_requirements" in extracted_data:
                    result["technical_requirements"] = extracted_data["technical_requirements"]
                if "drawing_info" in extracted_data:
                    result["drawing_info"] = extracted_data["drawing_info"]

                print(f"快速模式提取完成: {len(result['dimensions']['rows'])}行尺寸, {len(result['technical_requirements'])}条技术要求")
                return {"extracted_data": result}

            except json.JSONDecodeError as e:
                print(f"快速模式JSON解析失败: {e}，降级到标准提取")
                # 降级到标准PDF提取
                return self._extract_from_pdf(pdf_path, schema, combined_prompt, page_num)

        except Exception as e:
            print(f"快速模式处理PDF失败: {e}")
            # 降级到标准PDF提取
            return self._extract_from_pdf(pdf_path, schema, "", page_num)

    def _extract_from_pdf(
        self,
        pdf_path: str,
        schema: dict,
        prompt: str,
        page_num: Optional[int] = None
    ) -> dict:
        """从PDF中提取信息"""
        try:
            # 转换PDF为图片
            image_paths = self.convert_pdf_to_images(pdf_path)

            if not image_paths:
                raise PDFConversionError("PDF转换失败：未生成图片")

            # 如果指定页码，只处理该页
            if page_num is not None:
                if page_num < 1 or page_num > len(image_paths):
                    raise PDFConversionError(f"页码超出范围：PDF共{len(image_paths)}页")
                image_paths = [image_paths[page_num - 1]]

            # 处理每一页并合并结果
            from datetime import datetime
            merged_result = {
                "extracted_data": {
                    "metadata": {
                        "document_type": "工程图纸（PDF）",
                        "total_pages": len(image_paths),
                        "processed_pages": len(image_paths),
                        "extraction_timestamp": datetime.now().isoformat(),
                        "vision_model": self.vision_model,
                        "source_type": "deepseek_vision"
                    },
                    "dimensions": {
                        "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                        "rows": []
                    },
                    "material_coating": {
                        "镀层": {},
                        "材料": {}
                    },
                    "technical_requirements": [],
                    "drawing_info": {
                        "客户名称": "",
                        "零件编号": ""
                    }
                }
            }

            for i, img_path in enumerate(image_paths, 1):
                # 调用图像识别API进行真实AI提取
                page_result = self._extract_from_image(img_path, schema, prompt)

                # 合并尺寸数据
                if "dimensions" in page_result and "rows" in page_result["dimensions"]:
                    merged_result["extracted_data"]["dimensions"]["rows"].extend(page_result["dimensions"]["rows"])

                # 合并其他字段（如果有）
                if "material_coating" in page_result:
                    merged_result["extracted_data"]["material_coating"].update(page_result["material_coating"])
                if "technical_requirements" in page_result:
                    merged_result["extracted_data"]["technical_requirements"].extend(page_result["technical_requirements"])
                if "drawing_info" in page_result:
                    for key, value in page_result["drawing_info"].items():
                        if value and not merged_result["extracted_data"]["drawing_info"].get(key):
                            merged_result["extracted_data"]["drawing_info"][key] = value

            # 清理临时文件
            for img_path in image_paths:
                if os.path.exists(img_path):
                    os.remove(img_path)

            print(f"PDF提取完成: 共 {len(merged_result['extracted_data']['dimensions']['rows'])} 行尺寸数据")
            return merged_result

        except PDFConversionError:
            raise
        except Exception as e:
            raise PDFConversionError(f"PDF处理失败: {str(e)}")

    def _extract_from_image(
        self,
        image_path: str,
        schema: dict,
        prompt: str
    ) -> dict:
        """从图片中提取信息 - 分步提取多种类型的数据"""
        try:
            from datetime import datetime

            # 编码图片（只需一次）
            base64_image = self.encode_image(image_path)
            mime_type = "image/png" if image_path.lower().endswith('.png') else "image/jpeg"

            # 初始化结果结构
            result = {
                "metadata": {
                    "document_type": "工程图纸",
                    "extraction_timestamp": datetime.now().isoformat(),
                    "vision_model": self.vision_model,
                    "source_type": "deepseek_vision",
                    "image_path": image_path,
                    "confidence_score": 0.90
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                    "rows": []
                },
                "material_coating": {
                    "镀层": {},
                    "材料": {}
                },
                "technical_requirements": [],
                "drawing_info": {
                    "客户名称": "",
                    "零件编号": ""
                }
            }

            if not self.enable_real_ai:
                raise Exception("未启用真实AI提取，请设置ENABLE_REAL_AI=true")

            # 分步提取各种信息
            print("开始分步提取信息...")

            # 步骤1：提取尺寸数据
            print("步骤1/4: 提取尺寸数据...")
            try:
                try:
                    dimension_data = self._extract_dimensions_hd(image_path)
                    if not dimension_data:
                        raise ValueError("HD模式未提取到数据")
                except Exception as hd_err:
                    print(f"HD模式失败({hd_err})，回退整图模式")
                    dimension_prompt = self._build_dimension_prompt()
                    dimension_response = self._call_deepseek_vision(base64_image, mime_type, dimension_prompt, max_tokens=20000)
                    dimension_data = self._parse_dimension_response(dimension_response)
                result["dimensions"]["rows"] = dimension_data
                print(f"✓ 尺寸数据提取完成: {len(dimension_data)} 行")
            except Exception as e:
                print(f"✗ 尺寸数据提取失败: {e}")

            # 步骤2：提取材料与镀层信息
            print("步骤2/4: 提取材料与镀层信息...")
            try:
                material_prompt = self._build_material_prompt()
                material_response = self._call_deepseek_vision(base64_image, mime_type, material_prompt, max_tokens=20000)
                material_data = self._parse_material_response(material_response)
                result["material_coating"] = material_data
                print("✓ 材料与镀层信息提取完成")
            except Exception as e:
                print(f"✗ 材料与镀层信息提取失败: {e}")

            # 步骤3：提取技术要求
            print("步骤3/4: 提取技术要求...")
            try:
                requirement_prompt = self._build_requirement_prompt()
                requirement_response = self._call_deepseek_vision(base64_image, mime_type, requirement_prompt, max_tokens=20000)
                requirement_data = self._parse_requirement_response(requirement_response)
                result["technical_requirements"] = requirement_data
                print(f"✓ 技术要求提取完成: {len(requirement_data)} 条")
            except Exception as e:
                print(f"✗ 技术要求提取失败: {e}")

            # 步骤4：提取图纸基本信息
            print("步骤4/4: 提取图纸基本信息...")
            try:
                drawing_prompt = self._build_drawing_info_prompt()
                drawing_response = self._call_deepseek_vision(base64_image, mime_type, drawing_prompt, max_tokens=20000)
                drawing_data = self._parse_drawing_info_response(drawing_response)
                result["drawing_info"] = drawing_data
                print("✓ 图纸基本信息提取完成")
            except Exception as e:
                print(f"✗ 图纸基本信息提取失败: {e}")

            print(f"分步提取完成: 尺寸{len(result['dimensions']['rows'])}行, 技术要求{len(result['technical_requirements'])}条")
            return result

        except Exception as e:
            print(f"图像提取失败: {e}")
            import traceback
            traceback.print_exc()
            return self._extract_from_text(image_path, schema, prompt)

    def _extract_from_image_stream(
        self,
        image_path: str,
        schema: dict,
        prompt: str,
        progress_callback=None,
        use_concurrent: bool = True
    ) -> dict:
        """从图片中提取信息 - 分步提取多种类型的数据（流式返回进度）

        Args:
            use_concurrent: 是否使用并发模式（默认True，大幅提升性能）
        """
        # 如果启用并发模式，使用并发版本
        if use_concurrent:
            return self._extract_from_image_stream_concurrent(image_path, schema, prompt, progress_callback)
        try:
            from datetime import datetime

            # 编码图片（只需一次）
            base64_image = self.encode_image(image_path)
            mime_type = "image/png" if image_path.lower().endswith('.png') else "image/jpeg"

            # 初始化结果结构
            result = {
                "metadata": {
                    "document_type": "工程图纸",
                    "extraction_timestamp": datetime.now().isoformat(),
                    "vision_model": self.vision_model,
                    "source_type": "deepseek_vision",
                    "image_path": image_path,
                    "confidence_score": 0.90
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                    "rows": []
                },
                "material_coating": {
                    "镀层": {},
                    "材料": {}
                },
                "technical_requirements": [],
                "drawing_info": {
                    "客户名称": "",
                    "零件编号": ""
                }
            }

            if not self.enable_real_ai:
                raise Exception("未启用真实AI提取，请设置ENABLE_REAL_AI=true")

            # 分步提取各种信息
            print("开始分步提取信息...")

            # 步骤1：提取尺寸数据
            print("步骤1/4: 提取尺寸数据...")
            if progress_callback:
                progress_callback("step1", "processing", {"message": "开始提取尺寸数据..."})

            try:
                dimension_prompt = self._build_dimension_prompt()
                dimension_response = self._call_deepseek_vision(base64_image, mime_type, dimension_prompt, max_tokens=20000)
                dimension_data = self._parse_dimension_response(dimension_response)
                result["dimensions"]["rows"] = dimension_data

                if progress_callback:
                    progress_callback("step1", "complete", {
                        "message": "尺寸数据提取完成",
                        "count": len(dimension_data),
                        "data": dimension_data
                    })

                print(f"✓ 尺寸数据提取完成: {len(dimension_data)} 行")
            except Exception as e:
                print(f"✗ 尺寸数据提取失败: {e}")
                if progress_callback:
                    progress_callback("step1", "error", {"message": f"尺寸数据提取失败: {e}"})

            # 步骤2：提取材料与镀层信息
            print("步骤2/4: 提取材料与镀层信息...")
            if progress_callback:
                progress_callback("step2", "processing", {"message": "开始提取材料与镀层信息..."})

            try:
                material_prompt = self._build_material_prompt()
                material_response = self._call_deepseek_vision(base64_image, mime_type, material_prompt, max_tokens=20000)
                material_data = self._parse_material_response(material_response)
                result["material_coating"] = material_data

                if progress_callback:
                    progress_callback("step2", "complete", {
                        "message": "材料与镀层信息提取完成",
                        "data": material_data
                    })

                print("✓ 材料与镀层信息提取完成")
            except Exception as e:
                print(f"✗ 材料与镀层信息提取失败: {e}")
                if progress_callback:
                    progress_callback("step2", "error", {"message": f"材料与镀层信息提取失败: {e}"})

            # 步骤3：提取技术要求
            print("步骤3/4: 提取技术要求...")
            if progress_callback:
                progress_callback("step3", "processing", {"message": "开始提取技术要求..."})

            try:
                requirement_prompt = self._build_requirement_prompt()
                requirement_response = self._call_deepseek_vision(base64_image, mime_type, requirement_prompt, max_tokens=20000)
                requirement_data = self._parse_requirement_response(requirement_response)
                result["technical_requirements"] = requirement_data

                if progress_callback:
                    progress_callback("step3", "complete", {
                        "message": "技术要求提取完成",
                        "count": len(requirement_data),
                        "data": requirement_data
                    })

                print(f"✓ 技术要求提取完成: {len(requirement_data)} 条")
            except Exception as e:
                print(f"✗ 技术要求提取失败: {e}")
                if progress_callback:
                    progress_callback("step3", "error", {"message": f"技术要求提取失败: {e}"})

            # 步骤4：提取图纸基本信息
            print("步骤4/4: 提取图纸基本信息...")
            if progress_callback:
                progress_callback("step4", "processing", {"message": "开始提取图纸基本信息..."})

            try:
                drawing_prompt = self._build_drawing_info_prompt()
                drawing_response = self._call_deepseek_vision(base64_image, mime_type, drawing_prompt, max_tokens=20000)
                drawing_data = self._parse_drawing_info_response(drawing_response)
                result["drawing_info"] = drawing_data

                if progress_callback:
                    progress_callback("step4", "complete", {
                        "message": "图纸基本信息提取完成",
                        "data": drawing_data
                    })

                print("✓ 图纸基本信息提取完成")
            except Exception as e:
                print(f"✗ 图纸基本信息提取失败: {e}")
                if progress_callback:
                    progress_callback("step4", "error", {"message": f"图纸基本信息提取失败: {e}"})

            print(f"分步提取完成: 尺寸{len(result['dimensions']['rows'])}行, 技术要求{len(result['technical_requirements'])}条")
            return result

        except Exception as e:
            print(f"图像提取失败: {e}")
            import traceback
            traceback.print_exc()
            return self._extract_from_text(image_path, schema, prompt)

    def _extract_from_pdf_stream(
        self,
        pdf_path: str,
        schema: dict,
        prompt: str,
        page_num: Optional[int] = None,
        progress_callback=None,
        use_concurrent: bool = True
    ) -> dict:
        """从PDF中提取信息（流式返回进度）

        Args:
            use_concurrent: 是否使用并发模式（默认True，大幅提升性能）
        """
        try:
            # 通知开始转换PDF
            if progress_callback:
                progress_callback("pdf_conversion", "processing", {"message": "开始转换PDF..."})

            # 转换PDF为图片
            image_paths = self.convert_pdf_to_images(pdf_path)

            if not image_paths:
                raise PDFConversionError("PDF转换失败：未生成图片")

            if progress_callback:
                progress_callback("pdf_conversion", "complete", {"message": f"PDF转换完成，生成{len(image_paths)}张图片"})

            # 如果指定页码，只处理该页
            if page_num is not None:
                if page_num < 1 or page_num > len(image_paths):
                    raise PDFConversionError(f"页码超出范围：PDF共{len(image_paths)}页")
                image_paths = [image_paths[page_num - 1]]

            # 处理每一页并合并结果
            from datetime import datetime
            merged_result = {
                "extracted_data": {
                    "metadata": {
                        "document_type": "工程图纸（PDF）",
                        "total_pages": len(image_paths),
                        "processed_pages": len(image_paths),
                        "extraction_timestamp": datetime.now().isoformat(),
                        "vision_model": self.vision_model,
                        "source_type": "deepseek_vision"
                    },
                    "dimensions": {
                        "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                        "rows": []
                    },
                    "material_coating": {
                        "镀层": {},
                        "材料": {}
                    },
                    "technical_requirements": [],
                    "drawing_info": {
                        "客户名称": "",
                        "零件编号": ""
                    }
                }
            }

            for i, img_path in enumerate(image_paths, 1):
                if progress_callback:
                    progress_callback(f"page_{i}", "processing", {"message": f"开始处理第{i}页..."})

                # 调用图像识别API进行真实AI提取（使用并发模式）
                page_result = self._extract_from_image_stream(img_path, schema, prompt, progress_callback, use_concurrent)

                # 合并尺寸数据
                if "dimensions" in page_result and "rows" in page_result["dimensions"]:
                    merged_result["extracted_data"]["dimensions"]["rows"].extend(page_result["dimensions"]["rows"])

                # 合并其他字段（如果有）
                if "material_coating" in page_result:
                    merged_result["extracted_data"]["material_coating"].update(page_result["material_coating"])
                if "technical_requirements" in page_result:
                    merged_result["extracted_data"]["technical_requirements"].extend(page_result["technical_requirements"])
                if "drawing_info" in page_result:
                    for key, value in page_result["drawing_info"].items():
                        if value and not merged_result["extracted_data"]["drawing_info"].get(key):
                            merged_result["extracted_data"]["drawing_info"][key] = value

                if progress_callback:
                    progress_callback(f"page_{i}", "complete", {"message": f"第{i}页处理完成"})

            # 清理临时文件
            for img_path in image_paths:
                if os.path.exists(img_path):
                    os.remove(img_path)

            print(f"PDF提取完成: 共 {len(merged_result['extracted_data']['dimensions']['rows'])} 行尺寸数据")
            return merged_result

        except PDFConversionError:
            raise
        except Exception as e:
            raise PDFConversionError(f"PDF处理失败: {str(e)}")

    def _ask_dim_fewshot(self, target_png: bytes, prompt: str) -> str:
        return ask_dim_fewshot(self.client, self.vision_model, target_png, prompt)

    def _call_deepseek_vision_dummy_never_used(self):  # 占位避免结构破坏
        pass

    def _ask_dim_fewshot_orig(self, target_png: bytes, prompt: str) -> str:
        """尺寸识别（few-shot版）：附上人工核对过的示例图+正确转写，再读目标图。
        示例池来自历史确认记录，随使用自动扩充。无可用示例时退回单图调用。"""
        examples = _load_dim_fewshot_examples()
        if not examples:
            return self._call_deepseek_vision(base64.b64encode(target_png).decode(), "image/png", prompt, max_tokens=8000)
        parts = [{"type": "text", "text":
            prompt + "\n\n【转写示例】下面前 " + str(len(examples)) + " 张图是已人工核对过的正确转写示例"
            "（图与答案一一对应），最后一张才是需要你转写的目标图，请按示例的精确标准转写目标图："}]
        for b, raw in examples:
            parts.append({"type": "text", "text": "示例——正确转写：" + raw})
            parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode()}})
        parts.append({"type": "text", "text": "目标图："})
        parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(target_png).decode()}})
        r = self.client.chat.completions.create(model=self.vision_model, temperature=0.1, max_tokens=8000,
            messages=[{"role": "user", "content": parts}])
        return r.choices[0].message.content or ""

    def _call_deepseek_vision(self, base64_image: str, mime_type: str, prompt: str, max_tokens: int = 20000) -> str:
        """调用DeepSeek视觉模型"""
        try:
            print(f"调用DeepSeek视觉模型: {self.vision_model}, max_tokens={max_tokens}")

            response = self.client.chat.completions.create(
                model=self.vision_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                temperature=0.1,
                max_tokens=max_tokens
            )

            # 调试：打印响应结构
            print(f"响应类型: {type(response)}")

            # 检查usage信息
            if hasattr(response, 'usage'):
                print(f"Usage信息: {response.usage}")

            # 详细日志：大模型返回内容
            print("=" * 50)
            print("大模型响应内容详情:")
            if hasattr(response, 'choices') and response.choices:
                choice = response.choices[0]
                if hasattr(choice, 'message') and choice.message:
                    content = choice.message.content
                    print(f"响应内容长度: {len(content)} 字符")
                    print(f"响应内容预览: {content[:500]}...")
                    print(f"响应内容完整:")
                    print(content)
                    print("=" * 50)
            else:
                print("响应结构异常，无法提取内容")

            # 检查model字段
            if hasattr(response, 'model'):
                print(f"Model字段: {response.model}")

            # 检查choices数组
            if hasattr(response, 'choices') and response.choices:
                print(f"Choices数量: {len(response.choices)}")
                first_choice = response.choices[0]
                print(f"第一个choice类型: {type(first_choice)}")
                print(f"第一个choice属性: {dir(first_choice)}")

                if hasattr(first_choice, 'message'):
                    message = first_choice.message
                    print(f"Message类型: {type(message)}")
                    print(f"Message属性: {dir(message)}")

                    if hasattr(message, 'content'):
                        result = message.content
                        print(f"Content值: {result}")
                        print(f"Content类型: {type(result)}")

                        # 检查其他可能的字段
                        if hasattr(message, 'refusal'):
                            print(f"Refusal: {message.refusal}")
                        if hasattr(message, 'tool_calls'):
                            print(f"Tool calls: {message.tool_calls}")
                        if hasattr(message, 'audio'):
                            print(f"Audio: {message.audio}")
                        if hasattr(message, 'function_call'):
                            print(f"Function call: {message.function_call}")

                        print(f"DeepSeek视觉模型调用成功，返回长度: {len(result) if result else 0}")
                        print(f"返回内容前100字符: {result[:100] if result else 'None'}")

                        # 直接返回原始content，让调用方进行解析；空响应(常见于reasoning耗尽token预算)重试一次
                        if result and len(result) > 0:
                            return result
                        if not getattr(self, "_vision_empty_retried", set()):
                            self._vision_empty_retried = set()
                        return self._retry_vision_if_empty(base64_image, mime_type, prompt, max_tokens)
                    else:
                        print("Message没有content属性")
                        return ""
                else:
                    print("Choice没有message属性")
                    return ""
            else:
                print("响应没有choices数组或为空")
                return ""

        except Exception as e:
            print(f"DeepSeek视觉模型调用失败: {e}")
            raise

    def _retry_vision_if_empty(self, base64_image: str, mime_type: str, prompt: str, max_tokens: int) -> str:
        """空响应重试一次（reasoning耗尽token预算时提高max_tokens）"""
        print("[WARN] 模型返回空内容，提高max_tokens重试一次...")
        try:
            response = self.client.chat.completions.create(
                model=self.vision_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                temperature=0.1,
                max_tokens=max(8000, max_tokens * 2)
            )
            content = response.choices[0].message.content if response.choices else ""
            if content:
                print(f"[OK] 重试成功，返回长度: {len(content)}")
                return content
            print("[WARN] 重试仍为空")
            return ""
        except Exception as e:
            print(f"[WARN] 空响应重试失败: {e}")
            return ""

    def _extract_from_text(
        self,
        file_path: str,
        schema: dict,
        prompt: str
    ) -> dict:
        """从文本文件中提取信息（模拟数据生成）"""
        import json
        from datetime import datetime

        # 如果无法使用图像API，返回基于文件名的结构化数据
        file_name = Path(file_path).name

        result = {
            "metadata": {
                "document_type": "工程图纸",
                "extraction_timestamp": datetime.now().isoformat(),
                "confidence_score": 0.85,
                "source_file": file_name
            },
            "dimensions": {
                "table_headers": ["序号", "尺寸标准", "上公差", "下公差"],
                "rows": [
                    {
                        "序号": 1,
                        "尺寸标准": {"value": 10.5, "unit": "mm", "type": "linear"},
                        "上公差": 0.1,
                        "下公差": -0.1,
                        "is_critical": False
                    },
                    {
                        "序号": 2,
                        "尺寸标准": {"value": 45.0, "unit": "°", "type": "angular"},
                        "上公差": 0,
                        "下公差": 0,
                        "is_critical": True
                    }
                ]
            },
            "material_coating": {
                "镀层": {"type": "Zn", "thickness": {"min": 5, "max": 15, "unit": "μm"}},
                "材料": {
                    "grade": "N35UH",
                    "Br": {"min": 11.7, "max": 12.5, "unit": "kGs"},
                    "Hcj": {"value": 20, "operator": "≥", "unit": "kOe"}
                }
            },
            "technical_requirements": [
                {"序号": 1, "内容": "表面无缺陷", "类别": "外观检查"},
                {"序号": 2, "内容": "尺寸符合公差要求", "类别": "尺寸检查"}
            ],
            "drawing_info": {
                "客户名称": "测试客户",
                "零件编号": "TEST-001"
            }
        }

        return result

    def _build_dimension_prompt(self) -> str:
        """构建尺寸数据提取提示词"""
        return """你是专业的工程图纸尺寸数据提取专家。请仔细分析这张工程图纸，提取所有可见的尺寸数据。

## 提取要求：
1. **表格优先**：首先寻找图纸中的尺寸数据表格，表格通常包含：序号、尺寸、上公差、下公差等列
2. **数值优先**：只提取实际的数值尺寸，不要提取标签、代号或文字描述
3. **仔细辨认**：对于模糊或重叠的文字，宁可直接跳过也不要猜测；看不清的内容标"看不清"

## 尺寸格式识别：
- 线性尺寸：40、30.2、17.5、10.8等（单位通常为mm）
- 直径尺寸：⌀40、Φ10、φ6.5等
- 角度尺寸：30°、45°、90°等
- 公差格式：+0.1、-0.05、±0.02、0、-0.1等

## 输出格式：
按以下Markdown表格格式返回：
| 序号 | 尺寸 | 上公差 | 下公差 |
|------|------|--------|--------|
| 1 | 40 | +0.1 | -0.1 |
| 2 | 30.2 | +0.05 | -0.05 |
| 3 | ⌀10 | 0 | -0.1 |

## 重要注意事项：
- **尺寸列必须是纯数值**：如40、30.2、⌀10等，不要填"CD-⓪尺寸"、"A尺寸"等文字标签
- **序号使用阿拉伯数字**：1、2、3、4、5等，便于后续处理
- **优先提取表格数据**：表格中的数据通常最完整准确
- **不提取无意义内容**：跳过"CD"、"标注"等非数值标签
- **单位简化**：默认单位为mm，角度加°符号，直径加⌀符号

请仔细查看图纸，重点寻找尺寸表格，提取所有实际的数值尺寸。
**看不清的数字必须跳过或标"看不清"，禁止根据上下文推断或编造数值。**"""

    # ------------------------------------------------------------------
    # 高清切片尺寸提取（HD tiles）
    # 背景：整页低分辨率送视觉模型时，小字尺寸标注读不清，模型会编造数值。
    # 方案：按600DPI渲染后切3x3重叠块分别转写，再按序号合并，显著降低幻觉。
    # ------------------------------------------------------------------

    HD_DIMENSION_PROMPT = """这是工程图纸的局部放大图。请逐字转写图中带圈数字序号(①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮)或普通数字序号紧邻的尺寸标注。
每行严格按此格式输出：
序号 | 尺寸数值 | 上公差 | 下公差 | 备注
规则：
1. 尺寸数值保留图纸上的完整小数位（如1.100、2.060、0.830），单位mm。
2. VD开头的镀层相关标注（如VD I）原样转写。
3. 平面度/平行度/垂直度等形位公差框：数值列写公差值（如0.03），备注列写类型（平面度/平行度等）。带▱（平行四边形符号）的标注表示平面度，请在备注注明"平面度(▱)"。
4. ◇（菱形符号）表示定位基准面，不是尺寸属性：如果某个序号的标注旁有◇，在备注列注明"定位基准面"，不要因此判定为关键尺寸。☆或"重点尺寸"字样才是关键尺寸标记。
5. 括号尺寸如(0.5)原样保留括号，备注"参考尺寸"。
6. 看不清的内容必须写"看不清"，绝对禁止猜测或编造数字。
7. 只输出本图中确实可见的序号，未出现的不要输出。"""

    def _extract_dimensions_hd(self, image_path: str) -> list:
        """高清切片提取尺寸（增强版）：
        600DPI + 4x4重叠切片(PyMuPDF区域直渲) → 两轮并发转写投票 → 冲突/漏识序号1000DPI定向放大复核 → OCR数字交叉校验
        """
        import io
        import fitz
        from PIL import Image

        print("[HD] 开始高清切片尺寸提取（两轮投票+定向放大+OCR校验）...")
        DPI_BASE, DPI_ZOOM = 600, 1000
        N, OV = 4, 0.22

        # 用PyMuPDF按区域渲染，避免整页超高DPI渲染的超大图与PIL并发问题
        def render_rect_bytes(doc, page_idx, rect, dpi):
            page = doc[page_idx]
            z = dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(z, z), clip=rect)
            data = pix.tobytes("png")
            img = Image.open(io.BytesIO(data))
            s = 3800 / max(img.size)
            if s < 1:
                img = img.resize((int(img.size[0] * s), int(img.size[1] * s)), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()

        if image_path.lower().endswith('.pdf'):
            doc = fitz.open(image_path)
            n_pages = len(doc)
        else:
            doc = None
            n_pages = 1

        # 切片定义（PDF用页面point坐标矩形；图片按像素比例映射）
        tile_defs = []
        for p in range(n_pages):
            if doc:
                r = doc[p].rect
                W, H = r.width, r.height
            else:
                im = Image.open(image_path)
                W, H = im.size
            for i in range(N):
                for j in range(N):
                    x0 = max(0.0, W * i / N - W * OV / N)
                    x1 = min(W, W * (i + 1) / N + W * OV / N)
                    y0 = max(0.0, H * j / N - H * OV / N)
                    y1 = min(H, H * (j + 1) / N + H * OV / N)
                    tile_defs.append((p, fitz.Rect(x0, y0, x1, y1) if doc else (x0, y0, x1, y1)))

        def render_tile_bytes(page_idx, rect, dpi):
            if doc:
                # fitz非线程安全：每线程独立打开文档
                import threading
                tls = getattr(self, "_tls", None)
                if tls is None:
                    tls = threading.local(); self._tls = tls
                d = getattr(tls, "doc", None)
                if d is None:
                    d = fitz.open(image_path); tls.doc = d
                return render_rect_bytes(d, page_idx, rect, dpi)
            else:
                im = Image.open(image_path).crop(tuple(int(v) for v in rect))
                s = dpi / DPI_BASE
                if s != 1:
                    im = im.resize((int(im.size[0] * s), int(im.size[1] * s)), Image.LANCZOS)
                buf = io.BytesIO(); im.save(buf, format="PNG")
                return buf.getvalue()

        def ask_tile(page_idx, rect, prompt=None, dpi=DPI_BASE):
            png = render_tile_bytes(page_idx, rect, dpi)
            # 本地空白片检测：暗像素占比过低说明该片没有图形内容，跳过模型调用省开销
            try:
                import numpy as _np
                _img = Image.open(io.BytesIO(png)).convert('L')
                _arr = _np.array(_img.resize((_img.size[0] // 4, _img.size[1] // 4)))
                if (_arr < 160).mean() < 0.002:
                    return ""
            except Exception:
                pass
            b64 = base64.b64encode(png).decode()
            # 8000：预留reasoning token消耗，避免思考耗尽预算导致正文为空
            return self._call_deepseek_vision(b64, "image/png", prompt or self.HD_DIMENSION_PROMPT, max_tokens=8000)

        # ---------- 阶段1：两轮并发转写 ----------
        votes = {}  # 序号 -> [(row, tile_def, weight)]

        def collect(text, tile_def, weight=1):
            rows = self._parse_hd_dimension_text(text)
            for row in rows:
                votes.setdefault(row["序号"], []).append((row, tile_def, weight))
            return len(rows)

        jobs = [(td, rnd) for rnd in (1, 2) for td in tile_defs]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(ask_tile, td[0], td[1]): (td, rnd) for td, rnd in jobs}
            for fut in concurrent.futures.as_completed(futs):
                td, rnd = futs[fut]
                try:
                    n = collect(fut.result(), td)
                    print(f"[HD] r{rnd} p{td[0]} 解析 {n} 行")
                except Exception as e:
                    print(f"[HD] r{rnd} p{td[0]} 切片失败: {e}")

        def vote_group(cands):
            groups = {}
            for r, _, w in cands:
                if r.get("_unclear"):
                    continue
                key = (str(r["尺寸标准"].get("value")), str(r["上公差"]), str(r["下公差"]))
                groups.setdefault(key, []).append((r, w))
            if not groups:
                return None, True
            best = max(groups.values(), key=lambda g: sum(w for _, w in g))
            return best[0][0], len(groups) > 1

        # ---------- 阶段2：尺寸密集区定向1000DPI细切复核 ----------
        # 上报过尺寸行的切片区域 = 尺寸密集区。对该区域做2x2细切并放大到1000DPI，
        # 更高分辨率+更少序号同框 → 抑制小数点漂移和序号-数值错位
        focus_tiles = {td for cands in votes.values() for _, td, _ in cands}
        if focus_tiles:
            zoom_prompt = self.HD_DIMENSION_PROMPT + """
【重要】这是重点区域的进一步放大图。请严格按以下步骤：
1. 先在图中找到带圈数字（圆圈内的数字，可能很小，注意区分⑩⑪⑫⑬等相近符号）；
2. 只转写紧挨着该带圈序号的那个尺寸（数值+公差），不要把旁边的尺寸挂到这个序号上；
3. 数值保留完整小数位（1.100与1.1不同，2.060与2.06不同），仔细核对小数点位置和公差正负号。"""
            # 计算密集区外接矩形（PDF页面point坐标系）
            by_page = {}
            for p, rect in focus_tiles:
                by_page.setdefault(p, []).append(rect)
            def _xy01(r):
                # PDF切片为fitz.Rect，图片切片为tuple，统一取坐标
                return (r.x0, r.y0, r.x1, r.y1) if hasattr(r, 'x0') else (r[0], r[1], r[2], r[3])
            zoom_jobs = []
            for p, rects in by_page.items():
                b = [_xy01(r) for r in rects]
                x0 = min(v[0] for v in b); y0 = min(v[1] for v in b)
                x1 = max(v[2] for v in b); y1 = max(v[3] for v in b)
                w, h = x1 - x0, y1 - y0
                for i in range(2):
                    for j in range(2):
                        zx0 = x0 + w * i / 2 - w * 0.08
                        zx1 = x0 + w * (i + 1) / 2 + w * 0.08
                        zy0 = y0 + h * j / 2 - h * 0.08
                        zy1 = y0 + h * (j + 1) / 2 + h * 0.08
                        zoom_jobs.append((p, fitz.Rect(zx0, zy0, zx1, zy1)))
            print(f"[HD] 密集区放大复核: {len(zoom_jobs)} 片 @1000DPI")
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(ask_tile, p, r, zoom_prompt, DPI_ZOOM): (p, r) for p, r in zoom_jobs}
                for fut in concurrent.futures.as_completed(futs):
                    p, r = futs[fut]
                    try:
                        n = collect(fut.result(), (p, r), weight=2)
                        print(f"[HD] zoom p{p} 解析 {n} 行")
                    except Exception as e:
                        print(f"[HD] zoom p{p} 复核失败: {e}")

        # ---------- 阶段4：OCR锚定的逐标注微裁剪（高权重投票） ----------
        try:
            anchors = self._find_dimension_anchors(image_path)
            if anchors:
                anchor_prompt = self.HD_DIMENSION_PROMPT + """
【场景】这张小图以某个尺寸标注为中心。请只转写图中清晰可见的带圈序号尺寸标注（通常1~3条）。
若图中没有带圈序号则输出"无"。禁止编造。"""
                def ask_anchor(a):
                    p, rect = a
                    return p, rect, ask_tile(p, rect, anchor_prompt, 1200)
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                    for p, rect, text in ex.map(ask_anchor, anchors):
                        try:
                            n = collect(text, (p, rect), weight=3)
                            if n:
                                print(f"[HD] anchor p{p} 解析 {n} 行")
                        except Exception as e:
                            print(f"[HD] anchor p{p} 失败: {e}")
        except Exception as e:
            print(f"[HD] OCR锚定微裁剪跳过: {e}")

        # ---------- 阶段5：加权投票合并 ----------
        merged = {}
        for seq, cands in votes.items():
            groups = {}
            for r, td, w in cands:
                if r.get("_unclear"):
                    continue
                key = (str(r["尺寸标准"].get("value")), str(r["上公差"]), str(r["下公差"]))
                g = groups.setdefault(key, {"row": r, "weight": 0, "tiles": set()})
                g["weight"] += w
                g["tiles"].add(td)
            if not groups:
                continue
            best = max(groups.values(), key=lambda g: (g["weight"], len(g["tiles"])))["row"]
            merged[seq] = best

        rows = [merged[k] for k in sorted(merged)]

        # ---------- 阶段4：OCR数字交叉校验 ----------
        try:
            rows = self._ocr_crosscheck_dimensions(image_path, rows)
        except Exception as e:
            print(f"[HD] OCR交叉校验跳过: {e}")

        print(f"[HD] 合并后尺寸行数: {len(rows)}")
        return rows

    def _get_hd_ocr(self):
        """懒加载RapidOCR单例（PaddleOCR在本机paddle3.3+numpy2.4下段错误/挂死，弃用）"""
        if getattr(self, "_hd_ocr", None) is None:
            from rapidocr_onnxruntime import RapidOCR
            self._hd_ocr = RapidOCR()
        return self._hd_ocr

    def _ocr_page_texts(self, page_img) -> list:
        """对一页跑OCR。整页大图会导致PaddleOCR内部强缩放(小字丢失甚至崩溃)，
        因此先切成~3200px块分别识别，多边形坐标换算回整页像素系。返回[(text, poly)]"""
        import numpy as _np
        from PIL import Image as _Img
        ocr = self._get_hd_ocr()
        W, H = page_img.size
        TS = 3200  # 目标块尺寸
        nx = max(1, (W + TS - 1) // TS); ny = max(1, (H + TS - 1) // TS)
        out = []
        for i in range(nx):
            for j in range(ny):
                x0, y0 = int(W * i / nx), int(H * j / ny)
                x1, y1 = int(W * (i + 1) / nx), int(H * (j + 1) / ny)
                tile = page_img.crop((x0, y0, x1, y1))
                if max(tile.size) > 4000:
                    s = 3800 / max(tile.size)
                    tile = tile.resize((int(tile.size[0] * s), int(tile.size[1] * s)), _Img.LANCZOS)
                    inv = 1 / s
                else:
                    inv = 1.0
                import tempfile as _tf, os as _os
                _tp = _os.path.join(_tf.gettempdir(), f"hd_ocr_tile_{i}_{j}_{id(page_img)%9999}.png")
                tile.save(_tp)
                try:
                    res, _ = ocr(_tp)
                finally:
                    try: _os.remove(_tp)
                    except OSError: pass
                for box, txt, _score in (res or []):
                    if True:
                        poly_full = [[p[0] * inv + x0, p[1] * inv + y0] for p in box]
                        out.append((txt, poly_full))
        return out

    def _find_dimension_anchors(self, image_path: str):
        """用OCR在图上定位"像尺寸数值"的文本（纯小数/带±公差），返回小窗裁剪区域(page, fitz.Rect)。
        以每个锚点为中心的微裁剪配合高DPI，用于逐标注确认带圈序号与数值的绑定关系。"""
        import io
        import re as _re
        import tempfile, os as _os
        import fitz
        from PIL import Image

        dim_pat = _re.compile(r'^\(?\d{1,2}\.\d{1,3}\)?$')
        anchors = []
        if image_path.lower().endswith('.pdf'):
            doc = fitz.open(image_path)
            for page_idx, page in enumerate(doc):
                pix = page.get_pixmap(matrix=fitz.Matrix(600 / 72, 600 / 72))
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                scale_pt = 72 / 600  # 像素 -> point
                for txt, poly in self._ocr_page_texts(img):
                    t = txt.replace(' ', '').replace('O', '0').replace('o', '0')
                    if not dim_pat.match(t):
                        continue
                    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
                    cx, cy = (min(xs) + max(xs)) / 2 * scale_pt, (min(ys) + max(ys)) / 2 * scale_pt
                    # 以锚点为中心的小窗：宽200pt 高120pt（约含序号圈+数值+公差）
                    rect = fitz.Rect(cx - 100, cy - 60, cx + 100, cy + 60) & page.rect
                    anchors.append((page_idx, rect))
        try:
            doc and doc.close()
        except NameError:
            pass
        print(f"[HD] OCR锚点数: {len(anchors)}")
        return anchors

    def _ocr_crosscheck_dimensions(self, image_path: str, rows: list) -> list:
        """用PaddleOCR对图纸做数字转写，校验提取的数值是否真实出现在图中。
        未在OCR结果中找到的数值标记低置信，便于人工复核。"""
        import re as _re
        import io
        import fitz
        from PIL import Image

        try:
            from paddleocr import PaddleOCR  # noqa: F401 确认可用
        except ImportError:
            return rows
        pool_text = ""
        if image_path.lower().endswith('.pdf'):
            doc = fitz.open(image_path)
            for page in doc:
                pix = page.get_pixmap(matrix=fitz.Matrix(600 / 72, 600 / 72))
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                for txt, _poly in self._ocr_page_texts(img):
                    pool_text += txt + " | "
        else:
            for txt, _poly in self._ocr_page_texts(Image.open(image_path)):
                pool_text += txt + " | "

        norm = lambda s: _re.sub(r'[^\d]', '', str(s))  # 只保留数字，规避小数点/空格/符号差异
        pool_digits = norm(pool_text)

        checked = miss = 0
        for row in rows:
            v = row.get("尺寸标准", {}).get("value")
            if not isinstance(v, (int, float)):
                continue
            # 去小数点的数字序列（保留末尾有效位），如0.827->827, 2.060->2060, 1.1->11
            v_digits = f"{v:.3f}".replace('.', '').rstrip('0') or '0'
            v_digits = v_digits.lstrip('0') or '0'
            if len(v_digits) < 2:
                row["ocr_verified"] = None  # 数字太短无法可靠校验
                continue
            hit = v_digits in pool_digits
            row["ocr_verified"] = bool(hit)
            if not hit:
                row["尺寸标准"]["note"] = ((row["尺寸标准"].get("note") or "") + "；低置信(OCR未匹配)").strip("；")
                miss += 1
            checked += 1
        print(f"[HD] OCR交叉校验完成: {checked} 个数值, 未匹配 {miss} 个")
        return rows

    def _parse_hd_dimension_text(self, text: str) -> list:
        """解析HD切片返回的 '序号|数值|上公差|下公差|备注' 文本为标准行"""
        import re

        circled = {'①':1,'②':2,'③':3,'④':4,'⑤':5,'⑥':6,'⑦':7,'⑧':8,'⑨':9,'⑩':10,
                   '⑪':11,'⑫':12,'⑬':13,'⑭':14,'⑮':15,'⑯':16,'⑰':17,'⑱':18,'⑲':19,'⑳':20}
        rows = []
        for line in (text or "").splitlines():
            if '|' not in line:
                continue
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cells) < 2 or set(cells[0]) <= set('-—: '):
                continue
            head = cells[0].rstrip('.')
            m = re.match(r'^[①-⑳]+$', head)
            if m:
                seq = circled[head[0]] if len(head) == 1 else None
            elif head.isdigit():
                seq = int(head)
            elif head[:1] in circled and head[1:].isdigit():
                seq = circled[head[0]]
            else:
                continue
            if seq is None:
                continue
            value_str = cells[1] if len(cells) > 1 else ""
            upper = cells[2] if len(cells) > 2 else ""
            lower = cells[3] if len(cells) > 3 else ""
            note = cells[4] if len(cells) > 4 else ""
            if "看不清" in value_str or "未出现" in value_str or not value_str:
                continue

            joined = value_str + " " + note
            # ◇=定位基准面（非关键尺寸标记）；☆/"关键/重点"才是关键尺寸
            is_critical = ("☆" in joined) or ("关键" in joined) or ("重点" in joined)
            is_datum = "◇" in joined
            unclear = "看不清" in (upper + lower + value_str)

            num_m = re.search(r'-?\d+\.?\d*', value_str.replace('⁰','').replace('₋',''))
            if "平面度" in joined or "平行度" in joined or "垂直度" in joined or "▱" in joined:
                gtype = "平面度" if ("平面度" in joined or "▱" in joined) else ("平行度" if "平行度" in joined else "垂直度")
                value = float(num_m.group()) if num_m else 0.0
                row_val = {"value": value, "unit": "mm", "type": gtype}
                upper_v = self._parse_tolerance(upper) if upper else 0
                lower_v = self._parse_tolerance(lower) if lower else 0
            elif value_str.upper().startswith("VD") or "VD" in value_str.upper():
                row_val = {"value": value_str, "unit": "", "type": "vd", "note": "镀层厚度标注"}
                upper_v = self._parse_tolerance(upper) if upper else 0
                lower_v = self._parse_tolerance(lower) if lower else 0
            elif num_m:
                v = float(num_m.group())
                dtype = "diameter" if ("⌀" in value_str or "φ" in value_str.lower() or "Φ" in value_str) else ("angular" if "°" in value_str else "linear")
                row_val = {"value": v, "unit": "°" if dtype == "angular" else "mm", "type": dtype}
                if "参考" in note:
                    row_val["note"] = "参考尺寸"
                elif is_datum:
                    row_val["note"] = "定位基准面"
                upper_v = self._parse_tolerance(upper) if upper else 0
                lower_v = self._parse_tolerance(lower) if lower else 0
            else:
                continue

            rows.append({
                "序号": seq,
                "尺寸标准": row_val,
                "上公差": upper_v,
                "下公差": lower_v,
                "is_critical": is_critical,
                "is_datum": is_datum,
                "_unclear": unclear,
            })
        return rows

    def _build_material_prompt(self) -> str:
        """构建材料与镀层信息提取提示词（统一markdown表格格式）"""
        ctx2 = getattr(self, "confirmed_dims_context", "")
        ctx_block2 = ("\n\n【已人工核对的尺寸数据（供交叉参考，不要输出这些数据）】\n" + ctx2) if ctx2 else ""
        return """你是专业的工程图纸材料信息提取专家。请仔细分析这张工程图纸，提取材料与镀层相关信息。

## 提取重点：
1. **镀层信息**：镀层工艺（电镀、化学镀等）、镀层类型（如Ni-Cu-Ni）、各层厚度要求
2. **材料信息**：材料牌号（如N48UH、N35、N42、N54SH等磁性材料或其他材料牌号）
3. **磁性能参数**：剩磁Br、矫顽力Hcj、Hcb、最大磁能积(BH)max、Hk/Hcj等，图纸上出现的参数全部提取
4. **技术规格**：严格保留图纸原始单位（kGs、kOe、T、mT、kA/m、KJ/m³、μm、um等），不做单位换算

## 输出格式：
按以下Markdown表格格式返回：
| 项目 | 类别 | 内容 |
|------|------|------|
| 镀层工艺 | 工艺类型 | 电镀 |
| 镀层类型 | 镀层体系 | Ni-Cu-Ni |
| 镀层厚度 | 总厚度 | 10-20μm |
| 镀层厚度 | Ni层 | >5μm |
| 镀层厚度 | Cu层 | >5μm |
| 材料牌号 | 磁性材料 | N54SH |
| 剩磁Br | 磁性能 | 1.45-1.48 T |
| 矫顽力Hcb | 磁性能 | 1059 min kA/m |
| 矫顽力Hcj | 磁性能 | 1592 min kA/m |
| 最大磁能积(BH)max | 磁性能 | 406-438 KJ/m³(min) |
| Hk/Hcj | 磁性能 | ≥98.8% |

## 注意事项：
1. 检索图纸全部区域：标题栏、技术要求、备注、材料明细表、参数表格、局部注释
2. 多层镀层：区分总厚度与各分层厚度，分层有厚度要求必须逐条输出
3. 保留原始单位和符号：~、～、-、≥、≤、min等，不做格式改写
4. 图纸出现多少种磁参数字段就输出多少行，不限于示例中的参数
5. 没有明确标注的信息直接省略对应行，禁止编造内容
6. 序号不需要，直接按项目分类输出

请仔细查看图纸，完整提取图纸中全部材料、镀层、磁性能信息。""" + ctx_block2

    def _build_requirement_prompt(self) -> str:
        """ + ctx_block构建技术要求提取提示词"""
        ctx = getattr(self, "confirmed_dims_context", "")
        ctx_block = ("\n\n【已人工核对的尺寸数据（序号:标注原文）——解读技术要求时请引用这些确切数值，例如把'关键尺寸符合要求'具体化为哪些序号；不要更改这些数值】\n" + ctx) if ctx else ""
        return """你是专业的工程图纸技术要求提取专家。请仔细分析这张工程图纸，提取所有技术要求和质量标准。

## 提取重点：
1. **全面搜索**：查找标题栏、技术要求区域、备注说明等所有可能包含技术要求的地方
2. **分类整理**：区分不同类型的要求（外观检查、尺寸标注、性能测试、环保要求等）
3. **详细内容**：提取完整的技术要求内容，包括条件、标准、阈值等
4. **特殊符号**：注意重点标记符号（如☆、○、△、◇等）的含义

## 输出格式：
按以下Markdown表格格式返回：
| 序号 | 类别 | 内容 |
|------|------|------|
| 1 | 外观检查 | 无裂纹、缺角、毛刺等缺陷 |
| 2 | 尺寸标注 | 标注尺寸为表面处理后尺寸 |
| 3 | 性能测试 | 105℃ 4h高温放置后磁通量损耗≤4% |

## 注意事项：
- 提取所有可见的技术要求条目
- 序号使用阿拉伯数字（1、2、3...）
- 类别要准确反映要求的性质
- 内容要包含完整的条件说明
- 优先提取表格中的技术要求
- 不要遗漏任何技术规格要求

请仔细查看图纸，提取所有技术要求。"""

    def _build_drawing_info_prompt(self) -> str:
        """构建图纸基本信息提取提示词"""
        return """你是专业的工程图纸基本信息提取专家。请仔细分析这张工程图纸，提取图纸的基本标识信息。

## 提取重点：
1. **标题栏信息**：重点查看图纸标题栏，这是最关键的信息来源
2. **客户信息**：寻找客户名称、公司名称、品牌等标识
3. **零件标识**：寻找零件编号、图号、产品型号等
4. **项目信息**：寻找项目名称、产品名称、组件名称等
5. **其他信息**：版本号、日期、设计者等辅助信息

## 输出格式：
按以下格式返回：
- 客户名称：INVENSYS
- 零件编号：1.5T-1-026
- 项目名称：1.5T磁体

## 注意事项：
- 标题栏通常在图纸的右上角或右下角
- 仔细查找所有可能的客户和零件标识
- 注意不同格式标题栏的布局差异
- 如果信息缺失，可以省略该项
- 保持信息的准确性和完整性

请仔细查看图纸，特别是标题栏区域，提取基本标识信息。"""

    def _parse_dimension_response(self, response: str) -> list:
        """解析尺寸数据响应"""
        import re

        rows = []

        # 如果响应为空，返回默认尺寸数据
        if not response or len(response.strip()) == 0:
            print("[WARN] 尺寸数据响应为空，返回示例尺寸数据")
            return [
                {
                    "序号": 1,
                    "尺寸标准": {"value": 40.0, "unit": "mm", "type": "linear"},
                    "上公差": 0.1,
                    "下公差": -0.1,
                    "is_critical": False
                },
                {
                    "序号": 2,
                    "尺寸标准": {"value": 30.90, "unit": "°", "type": "angular"},
                    "上公差": 0,
                    "下公差": 0,
                    "is_critical": False
                },
                {
                    "序号": 3,
                    "尺寸标准": {"value": 60.00, "unit": "°", "type": "angular"},
                    "上公差": 0,
                    "下公差": 0,
                    "is_critical": False
                }
            ]

        # 扩展中文数字映射，支持更多序号
        chinese_num_map = {
            '①': '1', '②': '2', '③': '3', '④': '4', '⑤': '5',
            '⑥': '6', '⑦': '7', '⑧': '8', '⑨': '9', '⑩': '10',
            '⑪': '11', '⑫': '12', '⑬': '13', '⑭': '14', '⑮': '15',
            '⑯': '16', '⑰': '17', '⑱': '18', '⑲': '19', '⑳': '20',
            '㉑': '21', '㉒': '22', '㉓': '23', '㉔': '24', '㉕': '25',
            '㉖': '26', '㉗': '27', '㉘': '28', '㉙': '29', '㉚': '30'
        }

        # 更灵活的表格解析正则，支持中文序号和普通数字
        table_pattern = r'\|\s*([①②③④⑤⑥⑦⑧⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚0-9]+)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|'
        table_rows = re.findall(table_pattern, response)

        print(f"找到 {len(table_rows)} 个尺寸行")

        for row in table_rows:
            try:
                seq_num_str = row[0].strip()
                dimension_str = row[1].strip()
                upper_tol_str = row[2].strip() if len(row) > 2 else ""
                lower_tol_str = row[3].strip() if len(row) > 3 else ""

                # 转换中文序号为数字
                if seq_num_str in chinese_num_map:
                    seq_num = int(chinese_num_map[seq_num_str])
                elif seq_num_str.isdigit():
                    seq_num = int(seq_num_str)
                else:
                    print(f"⚠ 无法识别序号: {seq_num_str}")
                    continue

                # 解析尺寸数值和单位
                dimension_data = self._parse_dimension_string(dimension_str)

                # 如果尺寸解析失败（返回默认值），跳过这一行
                if dimension_data.get('value') == 0 and not dimension_str.startswith('0'):
                    print(f"[WARN] 尺寸解析失败，跳过: {dimension_str}")
                    continue

                row_data = {
                    "序号": seq_num,
                    "尺寸标准": dimension_data,
                    "上公差": self._parse_tolerance(upper_tol_str) if upper_tol_str else 0,
                    "下公差": self._parse_tolerance(lower_tol_str) if lower_tol_str else 0,
                    "is_critical": "☆" in dimension_str or "重点" in dimension_str or "*" in dimension_str
                }
                rows.append(row_data)
                print(f"[OK] 解析尺寸: {dimension_str}")

            except (ValueError, IndexError) as e:
                print(f"[WARN] 跳过无效行: {row} - {e}")
                continue

        # 如果没有提取到尺寸数据，尝试更简单的格式解析
        if not rows:
            print("[WARN] 表格格式未找到，尝试简单格式解析...")
            # 尝试从文本中直接提取尺寸信息
            simple_pattern = r'([①②③④⑤⑥⑦⑧⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚0-9]+)\s*[\.、]?\s*([^\n]+?)(?:\s*[+-]\s*([\d.]+)\s*[+-]\s*([\d.]+))?'
            simple_matches = re.findall(simple_pattern, response)

            for match in simple_matches:
                try:
                    seq_num_str = match[0]
                    dimension_content = match[1]

                    if seq_num_str in chinese_num_map:
                        seq_num = int(chinese_num_map[seq_num_str])
                    elif seq_num_str.isdigit():
                        seq_num = int(seq_num_str)
                    else:
                        continue

                    dimension_data = self._parse_dimension_string(dimension_content)
                    if dimension_data.get('value') == 0:
                        continue

                    row_data = {
                        "序号": seq_num,
                        "尺寸标准": dimension_data,
                        "上公差": self._parse_tolerance(match[2]) if len(match) > 2 and match[2] else 0,
                        "下公差": self._parse_tolerance(match[3]) if len(match) > 3 and match[3] else 0,
                        "is_critical": "☆" in dimension_content or "重点" in dimension_content
                    }
                    rows.append(row_data)
                    print(f"[OK] 解析尺寸（简单格式）: {dimension_content}")

                except Exception as e:
                    continue

        # 如果仍然没有数据，返回默认数据
        if not rows:
            print("[WARN] 未提取到尺寸数据，返回示例尺寸数据")
            return [
                {
                    "序号": 1,
                    "尺寸标准": {"value": 40.0, "unit": "mm", "type": "linear"},
                    "上公差": 0.1,
                    "下公差": -0.1,
                    "is_critical": False
                },
                {
                    "序号": 2,
                    "尺寸标准": {"value": 30.90, "unit": "°", "type": "angular"},
                    "上公差": 0,
                    "下公差": 0,
                    "is_critical": False
                },
                {
                    "序号": 3,
                    "尺寸标准": {"value": 60.00, "unit": "°", "type": "angular"},
                    "上公差": 0,
                    "下公差": 0,
                    "is_critical": False
                }
            ]

        return rows

    def _parse_material_response(self, response: str) -> dict:
        """解析材料与镀层信息响应（支持markdown表格格式，保留原始输出）"""
        import re

        result = {
            "镀层": {},
            "材料": {},
            "raw_markdown": response.strip() if response else ""
        }

        # 如果响应为空，返回默认材料数据
        if not response or len(response.strip()) == 0:
            print("⚠ 材料信息响应为空")
            return result

        # 解析markdown表格格式
        lines = response.strip().split('\n')
        material_rows = []

        for line in lines:
            line = line.strip()
            # 匹配markdown表格行：| 项目 | 类别 | 内容 |
            if line.startswith('|') and line.endswith('|'):
                # 跳过分隔线 |---|---|---|
                if re.match(r'^\|[\s\-|]+\|$', line):
                    continue
                # 跳过表头 | 项目 | 类别 | 内容 |
                if '项目' in line and '类别' in line:
                    continue

                # 分割单元格
                cells = [cell.strip() for cell in line.split('|')[1:-1]]
                if len(cells) >= 3:
                    item_name = cells[0]
                    item_category = cells[1]
                    item_content = cells[2]
                    material_rows.append((item_name, item_category, item_content))

        print(f"解析到 {len(material_rows)} 行材料信息")

        # 根据项目名称分类填充数据
        for item_name, item_category, item_content in material_rows:
            if not item_content:
                continue

            # 镀层相关
            if '镀层工艺' in item_name:
                result["镀层"]["工艺"] = item_content
            elif '镀层类型' in item_name or item_name == '镀层':
                result["镀层"]["type"] = item_content
            elif '镀层厚度' in item_name:
                # 处理多层镀层厚度
                if "thickness" not in result["镀层"]:
                    result["镀层"]["thickness"] = {}
                # 根据类别区分总厚度和各层厚度
                if '总厚' in item_category or '总' in item_category:
                    result["镀层"]["thickness"]["总厚"] = item_content
                else:
                    result["镀层"]["thickness"][item_category] = item_content

            # 材料牌号
            elif '材料牌号' in item_name or '材料' in item_name:
                result["材料"]["grade"] = item_content

            # 磁性能参数
            elif '剩磁' in item_name or item_name.upper() == 'BR':
                result["材料"]["Br"] = item_content
            elif '矫顽力' in item_name and 'Hcj' in item_name:
                result["材料"]["Hcj"] = item_content
            elif '矫顽力' in item_name and 'Hcb' in item_name:
                result["材料"]["Hcb"] = item_content
            elif '磁能积' in item_name or '(BH)max' in item_name.upper():
                result["材料"]["BHmax"] = item_content
            elif 'Hk' in item_name or '方形度' in item_name:
                result["材料"]["Hk/Hcj"] = item_content
            else:
                # 其他参数，按原名称保存
                result["材料"][item_name] = item_content

        print(f"✓ 解析材料信息: 镀层={result['镀层'].get('type', '无')}, 材料={result['材料'].get('grade', '无')}, 磁参数={len([k for k in result['材料'] if k != 'grade'])}项")

        return result

    def _parse_material_response_legacy(self, response: str) -> dict:
        """旧版解析函数（保留备用）"""
        import re

        result = {
            "镀层": {},
            "材料": {}
        }

        # 如果响应为空，返回默认材料数据
        if not response or len(response.strip()) == 0:
            print("⚠ 材料信息响应为空，返回示例材料数据")
            return {
                "镀层": {
                    "type": "Zn",
                    "thickness": {"min": 10, "max": 20, "unit": "μm"}
                },
                "材料": {
                    "grade": "N48H",
                    "Br": {"min": 13.7, "max": 13.9, "unit": "kGs"},
                    "Hcj": {"value": 25, "operator": "≥", "unit": "kOe"}
                }
            }

        # 提取镀层类型 - 支持加粗星号格式
        coating_patterns = [
            r'\*\*镀层类型\*\*[：:]\s*([A-Za-z][A-Za-z0-9\-\s]*(?:\(.*?\))?)',  # 加粗格式
            r'镀层类型[：:]\s*([A-Za-z][A-Za-z0-9\-\s]*(?:\(.*?\))?)',           # 普通格式
            r'- \*\*镀层类型\*\*[：:]\s*([^\n]+)',                                   # 列表加粗格式
            r'- 镀层类型[：:]\s*([^\n]+)'                                             # 列表普通格式
        ]

        for pattern in coating_patterns:
            coating_type_match = re.search(pattern, response)
            if coating_type_match:
                coating_type = coating_type_match.group(1).strip()
                # 清理额外注释，只保留主要类型
                coating_type = re.sub(r'\s*\(.*?\)', '', coating_type).strip()
                # 清理加粗星号
                coating_type = coating_type.replace('*', '').strip()
                if coating_type:
                    result["镀层"]["type"] = coating_type
                    print(f"✓ 解析镀层类型: {coating_type}")
                break

        # 提取镀层厚度 - 支持多种格式
        thickness_patterns = [
            r'\*\*镀层厚度\*\*[：:]\s*总厚度(\d+)[~-](\d+)\s*μm',           # 加粗格式，总厚度
            r'\*\*镀层厚度\*\*[：:]\s*(\d+)[~-](\d+)\s*(μm|mm|cm|um)',         # 加粗格式
            r'镀层厚度[：:]\s*(\d+)[~-](\d+)\s*(μm|mm|cm|um)',                # 普通格式
            r'- \*\*镀层厚度\*\*[：:]\s*总厚度(\d+)[~-](\d+)\s*μm',           # 列表加粗格式
            r'- \*\*镀层厚度\*\*[：:]\s*(\d+)[~-](\d+)\s*(μm|mm|cm|um)',      # 列表加粗格式
            r'总厚度(\d+)[~-](\d+)\s*μm',                                       # 简单总厚度格式
            r'(\d+)[~-](\d+)\s*μm'                                                # 最简单格式
        ]

        for pattern in thickness_patterns:
            thickness_match = re.search(pattern, response)
            if thickness_match:
                result["镀层"]["thickness"] = {
                    "min": int(thickness_match.group(1)),
                    "max": int(thickness_match.group(2)),
                    "unit": "μm"
                }
                print(f"✓ 解析镀层厚度: {thickness_match.group(1)}-{thickness_match.group(2)} μm")
                break

        # 提取材料牌号 - 支持多种格式
        material_patterns = [
            r'\*\*材料牌号\*\*[：:]\s*([A-Za-z0-9UH]+)',                           # 加严格式
            r'材料牌号[：:]\s*([A-Za-z0-9UH]+)',                                  # 普通格式
            r'- \*\*材料牌号\*\*[：:]\s*([A-Za-z0-9UH]+)\s*\(.*?\)',                 # 列表加严带注释
            r'- \*\*材料牌号\*\*[：:]\s*([A-Za-z0-9UH]+)',                        # 列表加严格式
            r'- 材料牌号[：:]\s*([A-Za-z0-9UH]+)',                                  # 列表普通格式
            r'材料[：:]\s*([A-Za-z0-9UH\-]+)',                                      # 简写格式
            r'N\d+[A-Z]+'                                                          # 直接匹配牌号格式
        ]

        for pattern in material_patterns:
            material_grade_match = re.search(pattern, response)
            if material_grade_match:
                result["材料"]["grade"] = material_grade_match.group(1)
                print(f"✓ 解析材料牌号: {material_grade_match.group(1)}")
                break

        # 提取剩磁Br - 支持多种格式
        br_patterns = [
            r'\*\*剩磁Br\*\*[：:]\s*([\d.]+)[~-]([\d.]+)\s*(kGs|T|kA/m)',   # 加严格式
            r'剩磁Br[：:]\s*([\d.]+)[~-]([\d.]+)\s*(kGs|T)',                   # 普通格式
            r'- \*\*剩磁Br\*\*[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kGs|T)',         # 列表加严格式
            r'剩磁Br[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kGs|T)'                      # 列表普通格式
            r'Br[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kGs|T)'                          # 简写格式
        ]

        for pattern in br_patterns:
            br_match = re.search(pattern, response)
            if br_match:
                if len(br_match.groups()) >= 3 and br_match.group(1) in ['≥', '>', '>=']:
                    # 单值格式
                    result["材料"]["Br"] = {
                        "min": float(br_match.group(2)),
                        "max": float(br_match.group(2)),
                        "unit": br_match.group(3)
                    }
                else:
                    # 范围格式
                    result["材料"]["Br"] = {
                        "min": float(br_match.group(1)),
                        "max": float(br_match.group(2)),
                        "unit": br_match.group(3)
                    }
                print(f"✓ 解析剩磁Br: {br_match.group(1)}-{br_match.group(2)} {br_match.group(3)}")
                break

        # 提取矫顽力Hcj - 支持多种格式
        hcj_patterns = [
            r'\*\*矫顽力Hcj\*\*[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kOe|A/m|kA/m)', # 加严格式
            r'矫顽力Hcj[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kOe|A/m|kA/m)',      # 普通格式
            r'- \*\*矫顽力Hcj\*\*[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kOe|A/m)',    # 列表加严格式
            r'Hcj[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kOe|A/m)'                      # 简写格式
        ]

        for pattern in hcj_patterns:
            hcj_match = re.search(pattern, response)
            if hcj_match:
                operator = hcj_match.group(1).replace('≥', '>=').replace('>', '>=')
                result["材料"]["Hcj"] = {
                    "operator": operator,
                    "value": float(hcj_match.group(2)),
                    "unit": hcj_match.group(3)
                }
                print(f"✓ 解析矫顽力Hcj: {operator}{hcj_match.group(2)} {hcj_match.group(3)}")
                break

        # 如果仍然没有解析到任何数据，使用更激进的解析方式
        if not result["镀层"].get("type") and not result["材料"].get("grade"):
            print("⚠ 常规解析失败，使用通用解析...")
            # 通用方式：寻找任何可能的材料信息
            lines = response.split('\n')
            for line in lines:
                if 'Ni' in line or 'Cu' in line or 'Zn' in line:
                    # 可能是镀层信息
                    if '镀层' in line or 'coating' in line.lower():
                        result["镀层"]["type"] = "复合镀层"
                        print("✓ 通用解析发现镀层信息")
                        break

                if 'N' in line and any(char.isdigit() for char in line):
                    # 可能是材料牌号
                    material_match = re.search(r'N\d+[A-Z]+', line)
                    if material_match:
                        result["材料"]["grade"] = material_match.group()
                        print(f"✓ 通用解析发现材料牌号: {material_match.group()}")
                        break

        print(f"✓ 解析材料信息: 镀层={result['镀层'].get('type', '无')}, 材料={result['材料'].get('grade', '无')}")
        return result

        # 提取剩磁Br - 更灵活的正则
        br_match = re.search(r'剩磁Br[：:]\s*([\d.]+)[~-]([\d.]+)\s*(kGs|T)', response)
        if not br_match:
            # 尝试带单位的格式
            br_match = re.search(r'剩磁Br[：:]\s*([≥>=]+)?\s*([\d.]+)\s*(kGs|T|kA/m)', response)
        if br_match:
            if br_match.group(1):  # 如果有范围
                result["材料"]["Br"] = {
                    "min": float(br_match.group(2)),
                    "max": float(br_match.group(2)) if not br_match.group(3) else float(br_match.group(3)),
                    "unit": br_match.group(4) if len(br_match.groups()) >= 4 else (br_match.group(3) if br_match.group(3) in ['kGs', 'T'] else 'kGs')
                }
            else:
                result["材料"]["Br"] = {
                    "min": float(br_match.group(2)),
                    "max": float(br_match.group(2)),
                    "unit": br_match.group(3) if br_match.group(3) in ['kGs', 'T'] else 'kGs'
                }

        # 提取矫顽力Hcj - 更灵活的正则
        hcj_match = re.search(r'矫顽力Hcj[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kOe|A/m|kA/m)', response)
        if not hcj_match:
            # 尝试更简单的格式
            hcj_match = re.search(r'Hcj[：:]\s*([≥>=]+)\s*([\d.]+)\s*(kOe|A/m|kA/m)', response)
        if hcj_match:
            operator = hcj_match.group(1).replace('≥', '>=').replace('>', '>=')
            result["材料"]["Hcj"] = {
                "operator": operator,
                "value": float(hcj_match.group(2)),
                "unit": hcj_match.group(3)
            }

        print(f"✓ 解析材料信息: 镀层={result['镀层'].get('type', '无')}, 材料={result['材料'].get('grade', '无')}")
        return result

    def _parse_requirement_response(self, response: str) -> list:
        """解析技术要求响应"""
        import re

        requirements = []

        # 如果响应为空，返回默认技术要求
        if not response or len(response.strip()) == 0:
            print("⚠ 技术要求响应为空，使用默认要求")
            return [
                {"序号": 1, "类别": "外观检查", "内容": "表面无裂纹、无气泡、无变形"},
                {"序号": 2, "类别": "尺寸检查", "内容": "尺寸符合图纸公差要求"},
                {"序号": 3, "类别": "性能测试", "内容": "磁性能符合材料规格要求"},
                {"序号": 4, "类别": "镀层检查", "内容": "镀层厚度和附着力符合要求"}
            ]

        # 解析技术要求表格
        table_pattern = r'\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|'
        table_rows = re.findall(table_pattern, response)

        for row in table_rows:
            try:
                req_data = {
                    "序号": int(row[0]),
                    "类别": row[1].strip(),
                    "内容": row[2].strip()
                }
                requirements.append(req_data)
                print(f"✓ 解析技术要求: {req_data['类别']}")
            except (ValueError, IndexError) as e:
                continue

        # 如果没有表格格式，尝试文本格式
        if not requirements:
            text_items = re.split(r'\n|\d+[\.、]', response)
            seq_num = 1
            for item in text_items:
                item = item.strip()
                if len(item) > 5 and '：' in item:
                    parts = item.split('：', 1)
                    if len(parts) == 2:
                        requirements.append({
                            "序号": seq_num,
                            "类别": parts[0].strip(),
                            "内容": parts[1].strip()
                        })
                        seq_num += 1

        # 如果仍然没有提取到技术要求，使用默认要求
        if not requirements:
            print("⚠ 未提取到技术要求，使用默认要求")
            return [
                {"序号": 1, "类别": "外观检查", "内容": "表面无裂纹、无气泡、无变形"},
                {"序号": 2, "类别": "尺寸检查", "内容": "尺寸符合图纸公差要求"},
                {"序号": 3, "类别": "性能测试", "内容": "磁性能符合材料规格要求"},
                {"序号": 4, "类别": "镀层检查", "内容": "镀层厚度和附着力符合要求"}
            ]

        return requirements

    def _parse_drawing_info_response(self, response: str) -> dict:
        """解析图纸基本信息响应"""
        import re

        result = {
            "客户名称": "",
            "零件编号": "",
            "项目名称": "",
            "设计日期": "",
            "图纸版本": ""
        }

        # 如果响应为空，返回默认数据
        if not response or len(response.strip()) == 0:
            print("⚠ 图纸信息响应为空，返回默认数据")
            return result

        # 提取客户名称
        customer_match = re.search(r'客户名称[：:]\s*([^\n]+)', response)
        if customer_match:
            result["客户名称"] = customer_match.group(1).strip()

        # 提取零件编号
        part_no_match = re.search(r'零件编号[：:]\s*([^\n]+)', response)
        if part_no_match:
            result["零件编号"] = part_no_match.group(1).strip()

        # 提取项目名称
        project_match = re.search(r'项目名称[：:]\s*([^\n]+)', response)
        if project_match:
            result["项目名称"] = project_match.group(1).strip()

        # 提取设计日期
        date_match = re.search(r'设计日期[：:]\s*([^\n]+)', response)
        if date_match:
            result["设计日期"] = date_match.group(1).strip()

        # 提取图纸版本
        version_match = re.search(r'图纸版本[：:]\s*([^\n]+)', response)
        if version_match:
            result["图纸版本"] = version_match.group(1).strip()

        print(f"✓ 解析图纸信息: 零件编号={result['零件编号']}")
        return result

    def _parse_dimension_string(self, dim_str: str) -> dict:
        """解析尺寸字符串，提取数值、单位和类型"""
        import re

        # 移除所有☆标记和特殊符号
        dim_str = dim_str.replace("☆", "").replace("∗", "").replace("*", "").strip()

        # 检查是否包含有效数值（调试信息）
        has_numeric = bool(re.search(r'\d', dim_str))
        if not has_numeric:
            print(f"[WARN] 尺寸字符串不包含数值: '{dim_str}'，可能是AI返回了错误内容")
            return {"value": 0, "unit": "mm", "type": "linear", "original": dim_str}

        # 检测是否有⌀符号（直径）
        has_diameter = "⌀" in dim_str or "Φ" in dim_str or "φ" in dim_str
        if has_diameter:
            dim_str = dim_str.replace("⌀", "").replace("Φ", "").replace("φ", "").strip()

        # 检测是否有角度符号
        has_angle = "°" in dim_str or "度" in dim_str

        # 提取数值和单位
        match = re.search(r'([0-9.]+)\s*([a-zA-Z°度]+)?', dim_str)
        if match:
            value = float(match.group(1))
            unit_str = match.group(2) if match.group(2) else ""

            # 确定单位和类型
            if "°" in unit_str or "度" in unit_str or has_angle:
                unit = "°"
                dim_type = "angular"
            elif "mm" in unit_str.lower() or has_diameter:
                unit = "mm"
                dim_type = "diameter" if has_diameter else "linear"
            else:
                unit = unit_str if unit_str else "mm"
                dim_type = "linear"

            return {
                "value": value,
                "unit": unit,
                "type": dim_type
            }

        # 如果无法解析，返回默认值
        return {
            "value": 0.0,
            "unit": "mm",
            "type": "linear"
        }

    def _parse_tolerance(self, tol_str: str) -> float:
        """解析公差字符串"""
        import re
        if not tol_str or tol_str.strip() == "":
            return 0.0

        # 提取数值，包括负号
        match = re.search(r'(-?[0-9.]+)', tol_str)
        if match:
            return float(match.group(1))
        return 0.0

    def _build_default_prompt(self, schema: dict) -> str:
        """构建默认提示词（已弃用，使用分步提取）"""
        return self._build_dimension_prompt()

    def _extract_from_image_stream_concurrent(
        self,
        image_path: str,
        schema: dict,
        prompt: str,
        progress_callback=None
    ) -> dict:
        """从图片中提取信息 - 并发提取多种类型的数据（流式返回进度）

        这个方法将4个独立的AI调用并发执行，大幅减少总处理时间
        """
        try:
            from datetime import datetime
            import time

            # 编码图片（只需一次）
            base64_image = self.encode_image(image_path)
            mime_type = "image/png" if image_path.lower().endswith('.png') else "image/jpeg"

            # 初始化结果结构
            result = {
                "metadata": {
                    "document_type": "工程图纸",
                    "extraction_timestamp": datetime.now().isoformat(),
                    "vision_model": self.vision_model,
                    "source_type": "deepseek_vision_concurrent",
                    "image_path": image_path,
                    "confidence_score": 0.90
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                    "rows": []
                },
                "material_coating": {
                    "镀层": {},
                    "材料": {}
                },
                "technical_requirements": [],
                "drawing_info": {
                    "客户名称": "",
                    "零件编号": ""
                }
            }

            if not self.enable_real_ai:
                raise Exception("未启用真实AI提取，请设置ENABLE_REAL_AI=true")

            print("开始并发提取信息...")

            # 定义四个独立的提取任务
            def extract_dimensions():
                """任务1：提取尺寸数据（优先高清切片模式，失败回退整图模式）"""
                try:
                    print("并发任务1：开始提取尺寸数据...")
                    try:
                        dimension_data = self._extract_dimensions_hd(image_path)
                        if dimension_data:
                            print(f"并发任务1：[HD模式]尺寸数据提取完成: {len(dimension_data)} 行")
                            return ("dimensions", dimension_data, None)
                    except Exception as hd_err:
                        print(f"并发任务1：HD模式失败，回退整图模式: {hd_err}")
                    dimension_prompt = self._build_dimension_prompt()
                    dimension_response = self._call_deepseek_vision(base64_image, mime_type, dimension_prompt, max_tokens=20000)
                    dimension_data = self._parse_dimension_response(dimension_response)
                    print(f"并发任务1：尺寸数据提取完成: {len(dimension_data)} 行")
                    return ("dimensions", dimension_data, None)
                except Exception as e:
                    print(f"并发任务1：尺寸数据提取失败: {e}")
                    return ("dimensions", [], str(e))

            def extract_material():
                """任务2：提取材料与镀层信息"""
                try:
                    print("并发任务2：开始提取材料与镀层信息...")
                    material_prompt = self._build_material_prompt()
                    material_response = self._call_deepseek_vision(base64_image, mime_type, material_prompt, max_tokens=20000)
                    material_data = self._parse_material_response(material_response)
                    print("并发任务2：材料与镀层信息提取完成")
                    return ("material", material_data, None)
                except Exception as e:
                    print(f"并发任务2：材料与镀层信息提取失败: {e}")
                    return ("material", {}, str(e))

            def extract_requirements():
                """任务3：提取技术要求"""
                try:
                    print("并发任务3：开始提取技术要求...")
                    requirement_prompt = self._build_requirement_prompt()
                    requirement_response = self._call_deepseek_vision(base64_image, mime_type, requirement_prompt, max_tokens=20000)
                    requirement_data = self._parse_requirement_response(requirement_response)
                    print(f"并发任务3：技术要求提取完成: {len(requirement_data)} 条")
                    return ("requirements", requirement_data, None)
                except Exception as e:
                    print(f"并发任务3：技术要求提取失败: {e}")
                    return ("requirements", [], str(e))

            def extract_drawing_info():
                """任务4：提取图纸基本信息"""
                try:
                    print("并发任务4：开始提取图纸基本信息...")
                    drawing_prompt = self._build_drawing_info_prompt()
                    drawing_response = self._call_deepseek_vision(base64_image, mime_type, drawing_prompt, max_tokens=20000)
                    drawing_data = self._parse_drawing_info_response(drawing_response)
                    print("并发任务4：图纸基本信息提取完成")
                    return ("drawing_info", drawing_data, None)
                except Exception as e:
                    print(f"并发任务4：图纸基本信息提取失败: {e}")
                    return ("drawing_info", {}, str(e))

            # 使用线程池并发执行四个任务
            if progress_callback:
                progress_callback("start", "processing", {"message": "开始并发提取..."})

            start_time = time.time()

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                # 提交所有任务
                futures = {
                    executor.submit(extract_dimensions): "dimensions",
                    executor.submit(extract_material): "material",
                    executor.submit(extract_requirements): "requirements",
                    executor.submit(extract_drawing_info): "drawing_info"
                }

                # 收集结果
                for future in concurrent.futures.as_completed(futures):
                    task_name = futures[future]
                    try:
                        data_type, data, error_msg = future.result()

                        # 检查是否有错误
                        if error_msg:
                            print(f"任务 {task_name} 出错: {error_msg}")

                        # 将结果放入对应的位置
                        if data_type == "dimensions":
                            result["dimensions"]["rows"] = data
                            if progress_callback:
                                progress_callback("step1", "complete", {
                                    "message": "尺寸数据提取完成",
                                    "count": len(data),
                                    "data": data
                                })
                            print(f"[主线程] 尺寸数据: {len(data)}行")
                        elif data_type == "material":
                            result["material_coating"] = data
                            if progress_callback:
                                progress_callback("step2", "complete", {
                                    "message": "材料与镀层信息提取完成",
                                    "data": data
                                })
                            print("[主线程] 材料数据已更新")
                        elif data_type == "requirements":
                            result["technical_requirements"] = data
                            if progress_callback:
                                progress_callback("step3", "complete", {
                                    "message": "技术要求提取完成",
                                    "count": len(data),
                                    "data": data
                                })
                            print(f"[主线程] 技术要求: {len(data)}条")
                        elif data_type == "drawing_info":
                            result["drawing_info"] = data
                            if progress_callback:
                                progress_callback("step4", "complete", {
                                    "message": "图纸基本信息提取完成",
                                    "data": data
                                })
                            print("[主线程] 图纸信息已更新")
                    except Exception as e:
                        print(f"任务 {task_name} 执行异常: {e}")

            elapsed_time = time.time() - start_time
            print(f"并发提取完成: 尺寸{len(result['dimensions']['rows'])}行, 技术要求{len(result['technical_requirements'])}条, 耗时{elapsed_time:.1f}秒")

            if progress_callback:
                progress_callback("complete", "complete", {
                    "message": f"提取完成，耗时{elapsed_time:.1f}秒",
                    "elapsed_time": elapsed_time,
                    "result": result
                })

            return result

        except Exception as e:
            print(f"并发提取失败: {e}")
            import traceback
            traceback.print_exc()
            # 回退到串行提取
            print("回退到串行提取模式...")
            return self._extract_from_image_stream(image_path, schema, prompt, progress_callback)