"""
信息提取服务
处理文件上传和信息提取逻辑
"""
from .llm_client import DeepSeekClient
from .hybrid_extraction import get_hybrid_service
import os
import tempfile
from pathlib import Path
import json


class ExtractionService:
    def __init__(self):
        self.api_key = os.getenv("DEEPSEEK_API_KEY", "")
        self.openai_key = os.getenv("OPENAI_API_KEY", "")
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
        self.enable_real_ai = os.getenv("ENABLE_REAL_AI", "false").lower() == "true"

        if not self.api_key:
            print("警告：未设置DEEPSEEK_API_KEY环境变量")

        self.client = DeepSeekClient(
            api_key=self.api_key or "demo-key",
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        )

        # 加载数据schema
        self.schema = self._load_schema()

        # 初始化混合提取服务
        self.hybrid_service = get_hybrid_service(self.client)

    def _load_schema(self) -> dict:
        """加载JSON Schema定义"""
        schema_path = Path(__file__).parent.parent.parent / "docs" / "image_extraction_schema.json"
        if schema_path.exists():
            with open(schema_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def extract(self, file_path: str, options: dict = None) -> dict:
        """
        从文件中提取结构化信息

        Args:
            file_path: 文件路径
            options: 提取选项（可选），可包含:
                - strategy: 提取策略 ("llm_only", "ocr_priority", "llm_priority", "ocr_only")
                - default: "llm_only"

        Returns:
            提取的结构化数据
        """
        try:
            # 检查文件是否存在
            if not Path(file_path).exists():
                raise FileNotFoundError(f"文件不存在: {file_path}")

            # 检查API密钥
            if not self.api_key:
                raise ValueError("未设置DEEPSEEK_API_KEY环境变量")

            # 获取提取策略
            strategy = (options or {}).get("strategy", "llm_only")
            use_fast = (options or {}).get("fast_mode", False)  # 快速模式选项
            print(f"开始提取文件: {file_path}, 策略: {strategy}, 快速模式: {use_fast}")

            # 根据策略选择提取方法
            if strategy == "ocr_priority":
                result = self.hybrid_service.extract_with_ocr_priority(file_path, self.schema)
            elif strategy == "llm_priority":
                result = self.hybrid_service.extract_with_llm_priority(file_path, self.schema)
            elif strategy == "ocr_only":
                result = self.hybrid_service.extract_fast_ocr_only(file_path, self.schema)
            elif strategy == "llm_fast":  # 新增快速模式
                result = self.client.extract_info_fast(
                    file_path=file_path,
                    schema=self.schema
                )
            else:  # llm_only (default)
                if use_fast:
                    result = self.client.extract_info_fast(
                        file_path=file_path,
                        schema=self.schema
                    )
                else:
                    result = self.client.extract_info(
                        file_path=file_path,
                        schema=self.schema
                    )

            print(f"提取成功，返回数据类型: {type(result)}")
            return result

        except FileNotFoundError as e:
            error_msg = f"文件不存在: {file_path}"
            print(f"错误: {error_msg}")
            raise ValueError(error_msg)
        except ValueError as e:
            error_msg = f"配置错误: {str(e)}"
            print(f"错误: {error_msg}")
            raise ValueError(error_msg)
        except Exception as e:
            error_msg = f"提取失败: {str(e)}"
            print(f"错误: {error_msg}")
            import traceback
            traceback.print_exc()
            raise Exception(error_msg)

    def extract_stream(self, file_path: str, progress_callback=None, strategy: str = "llm_only",
                       confirmed_dims: str = "") -> dict:
        """
        从文件中提取结构化信息（流式返回进度）

        Args:
            file_path: 文件路径
            progress_callback: 进度回调函数
            strategy: 提取策略 ("llm_only", "ocr_priority", "llm_priority", "ocr_only")

        Returns:
            提取的结构化数据
        """
        try:
            # 检查文件是否存在
            if not Path(file_path).exists():
                raise FileNotFoundError(f"文件不存在: {file_path}")

            # 检查API密钥
            if not self.api_key:
                raise ValueError("未设置DEEPSEEK_API_KEY环境变量")

            print(f"开始流式提取文件: {file_path}, 策略: {strategy}")

            # 根据策略选择提取方法
            if strategy == "ocr_priority":
                if progress_callback:
                    progress_callback({"step": 1, "total": 3, "message": "OCR优先混合提取"})
                result = self.hybrid_service.extract_with_ocr_priority(file_path, self.schema)
                if progress_callback:
                    progress_callback({"step": 3, "total": 3, "message": "提取完成"})
            elif strategy == "llm_priority":
                if progress_callback:
                    progress_callback({"step": 1, "total": 3, "message": "LLM优先混合提取"})
                result = self.hybrid_service.extract_with_llm_priority(file_path, self.schema)
                if progress_callback:
                    progress_callback({"step": 3, "total": 3, "message": "提取完成"})
            elif strategy == "ocr_only":
                if progress_callback:
                    progress_callback({"step": 1, "total": 2, "message": "纯OCR快速提取"})
                result = self.hybrid_service.extract_fast_ocr_only(file_path, self.schema)
                if progress_callback:
                    progress_callback({"step": 2, "total": 2, "message": "提取完成"})
            else:  # llm_only (default)
                self.client.confirmed_dims_context = (confirmed_dims or "")[:3000]
                result = self.client.extract_info_stream(
                    file_path=file_path,
                    schema=self.schema,
                    progress_callback=progress_callback
                )

            print(f"流式提取成功")
            return result

        except FileNotFoundError as e:
            error_msg = f"文件不存在: {file_path}"
            print(f"错误: {error_msg}")
            raise ValueError(error_msg)
        except ValueError as e:
            error_msg = f"配置错误: {str(e)}"
            print(f"错误: {error_msg}")
            raise ValueError(error_msg)
        except Exception as e:
            error_msg = f"流式提取失败: {str(e)}"
            print(f"错误: {error_msg}")
            import traceback
            traceback.print_exc()
            raise Exception(error_msg)

    def _get_mock_data(self) -> dict:
        """获取模拟数据（用于演示）"""
        return {
            "extracted_data": {
                "metadata": {
                    "document_type": "工程图纸（演示数据）",
                    "extraction_timestamp": "2024-08-28T10:30:00Z",
                    "confidence_score": 0.95
                },
                "dimensions": {
                    "table_headers": ["序号", "尺寸标准", "上公差", "下公差"],
                    "rows": [
                        {
                            "序号": 1,
                            "尺寸标准": {
                                "value": 0.4,
                                "unit": "mm",
                                "type": "linear"
                            },
                            "上公差": 0.05,
                            "下公差": -0.05,
                            "is_critical": False
                        },
                        {
                            "序号": 2,
                            "尺寸标准": {
                                "value": 30.00,
                                "unit": "°",
                                "type": "angular"
                            },
                            "上公差": 0,
                            "下公差": 0,
                            "is_critical": False
                        },
                        {
                            "序号": 5,
                            "尺寸标准": {
                                "value": 17.2,
                                "unit": "mm",
                                "type": "diameter",
                                "symbol": "⌀"
                            },
                            "上公差": 0,
                            "下公差": -0.1,
                            "is_critical": True
                        }
                    ]
                },
                "material_coating": {
                    "镀层": {
                        "type": "Ni",
                        "thickness": {
                            "min": 10,
                            "max": 20,
                            "unit": "μm"
                        }
                    },
                    "材料": {
                        "grade": "N48UH",
                        "Br": {
                            "min": 13.7,
                            "max": 13.89,
                            "unit": "kGs"
                        },
                        "Hcj": {
                            "value": 25,
                            "operator": "≥",
                            "unit": "kOe"
                        }
                    }
                },
                "technical_requirements": [
                    {
                        "序号": 1,
                        "内容": "无碎裂、缺损、生锈等缺陷",
                        "类别": "外观检查"
                    },
                    {
                        "序号": 2,
                        "内容": "标注尺寸为表面处理后尺寸",
                        "类别": "尺寸标注"
                    },
                    {
                        "序号": 5,
                        "内容": "125℃ 1000h高温放置减磁率4%以下",
                        "类别": "性能测试",
                        "条件": {
                            "温度": 125,
                            "温度单位": "℃",
                            "时间": 1000,
                            "时间单位": "h"
                        },
                        "标准": {
                            "类型": "减磁率",
                            "阈值": 4,
                            "单位": "%",
                            "比较": "以下"
                        }
                    },
                    {
                        "序号": 6,
                        "内容": "盐雾试验：盐雾实验24小时无生锈现象",
                        "类别": "耐腐蚀测试",
                        "条件": {
                            "时间": 24,
                            "时间单位": "h"
                        }
                    },
                    {
                        "序号": 7,
                        "内容": "打☆为重点尺寸",
                        "类别": "标注说明"
                    }
                ],
                "drawing_info": {
                    "客户名称": "演示客户",
                    "零件编号": "PART-001"
                }
            }
        }
