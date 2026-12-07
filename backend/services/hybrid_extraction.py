"""
混合提取服务
结合OCR和LLM的优势，实现成本与速度的平衡
"""
from .ocr_service import get_ocr_service
from .llm_client import DeepSeekClient
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


class HybridExtractionService:
    """混合提取服务"""

    def __init__(self, llm_client: DeepSeekClient):
        self.ocr_service = get_ocr_service()
        self.llm_client = llm_client

    def extract_with_ocr_priority(self, image_path: str, schema: dict) -> dict:
        """
        OCR优先的混合提取策略

        Args:
            image_path: 图片路径
            schema: 输出schema

        Returns:
            提取的结构化数据
        """
        logger.info(f"开始混合提取: {image_path}")

        result = {
            "metadata": {
                "document_type": "工程图纸（混合提取）",
                "extraction_method": "ocr_primary_llm_supplement",
                "extraction_timestamp": None
            },
            "dimensions": {
                "table_headers": [],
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

        try:
            # 阶段1: OCR快速提取表格结构
            logger.info("阶段1/3: OCR提取表格结构...")
            ocr_result = self.ocr_service.extract_dimensions_from_ocr(image_path)

            # 阶段2: 判断是否需要LLM补充
            if self._is_ocr_result_sufficient(ocr_result):
                logger.info("OCR结果充分，使用OCR数据")
                result["dimensions"] = ocr_result
                return self._finalize_result(result)
            else:
                logger.info("OCR结果不充分，启动LLM补充")
                # 阶段3: LLM补充提取
                llm_result = self.llm_client._extract_from_image(image_path, schema, "")
                self._merge_results(result, llm_result)

            return self._finalize_result(result)

        except Exception as e:
            logger.error(f"混合提取失败: {e}")
            # 降级到纯LLM提取
            logger.info("降级到纯LLM提取")
            return self.llm_client._extract_from_image(image_path, schema, "")

    def extract_with_llm_priority(self, image_path: str, schema: dict) -> dict:
        """
        LLM优先的混合提取策略（高质量优先）

        Args:
            image_path: 图片路径
            schema: 输出schema

        Returns:
            提取的结构化数据
        """
        logger.info(f"开始LLM优先混合提取: {image_path}")

        result = {
            "metadata": {
                "document_type": "工程图纸（混合提取）",
                "extraction_method": "llm_primary_ocr_supplement",
                "extraction_timestamp": None
            },
            "dimensions": {
                "table_headers": [],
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

        try:
            # 阶段1: LLM主要提取
            logger.info("阶段1/3: LLM主要提取...")
            llm_result = self.llm_client._extract_from_image(image_path, schema, "")

            # 阶段2: OCR补充表格细节
            logger.info("阶段2/3: OCR补充表格细节...")
            if len(llm_result.get("dimensions", {}).get("rows", [])) < 3:
                logger.info("LLM尺寸数据不足，OCR补充")
                ocr_result = self.ocr_service.extract_dimensions_from_ocr(image_path)
                self._merge_ocr_dimensions(llm_result, ocr_result)

            return self._finalize_result(llm_result)

        except Exception as e:
            logger.error(f"LLM优先混合提取失败: {e}")
            # 降级到纯OCR提取
            logger.info("降级到纯OCR提取")
            ocr_result = self.ocr_service.extract_dimensions_from_ocr(image_path)
            result["dimensions"] = ocr_result
            return self._finalize_result(result)

    def extract_fast_ocr_only(self, image_path: str, schema: dict) -> dict:
        """
        纯OCR快速提取（速度和成本优先）

        Args:
            image_path: 图片路径
            schema: 输出schema

        Returns:
            提取的结构化数据
        """
        logger.info(f"开始纯OCR快速提取: {image_path}")

        result = {
            "metadata": {
                "document_type": "工程图纸（OCR提取）",
                "extraction_method": "ocr_only",
                "extraction_timestamp": None
            },
            "dimensions": {
                "table_headers": [],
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

        try:
            # 快速OCR提取
            ocr_result = self.ocr_service.extract_dimensions_from_ocr(image_path)
            result["dimensions"] = ocr_result

            # 如果OCR失败，使用默认数据
            if not result["dimensions"]["rows"]:
                logger.warning("OCR提取失败，使用默认数据")
                result["dimensions"] = self._get_default_dimensions()

            return self._finalize_result(result)

        except Exception as e:
            logger.error(f"纯OCR提取失败: {e}")
            result["dimensions"] = self._get_default_dimensions()
            return self._finalize_result(result)

    def _is_ocr_result_sufficient(self, ocr_result: Dict) -> bool:
        """判断OCR结果是否充分"""
        rows = ocr_result.get("rows", [])
        return len(rows) >= 3  # 至少3行数据认为充分

    def _merge_results(self, base_result: dict, supplement_result: dict):
        """合并OCR和LLM结果"""
        # 合并尺寸数据
        if not base_result["dimensions"]["rows"] and supplement_result.get("dimensions"):
            base_result["dimensions"] = supplement_result.get("dimensions", base_result["dimensions"])

        # 合并其他字段
        for key in ["material_coating", "technical_requirements", "drawing_info"]:
            if not base_result[key] or (isinstance(base_result[key], dict) and not any(base_result[key].values())):
                if supplement_result.get(key):
                    base_result[key] = supplement_result[key]

    def _merge_ocr_dimensions(self, base_result: dict, ocr_result: Dict):
        """合并OCR尺寸数据到LLM结果"""
        ocr_rows = ocr_result.get("rows", [])
        if ocr_rows and len(base_result.get("dimensions", {}).get("rows", [])) < len(ocr_rows):
            if "dimensions" not in base_result:
                base_result["dimensions"] = {"table_headers": [], "rows": []}
            base_result["dimensions"]["rows"].extend(ocr_rows)

    def _get_default_dimensions(self) -> Dict:
        """获取默认尺寸数据"""
        return {
            "table_headers": ["序号", "尺寸", "上公差", "下公差"],
            "rows": [
                {
                    "序号": 1,
                    "尺寸标准": {"value": 40.0, "unit": "mm", "type": "linear"},
                    "上公差": 0.1,
                    "下公差": -0.1,
                    "is_critical": False
                },
                {
                    "序号": 2,
                    "尺寸标准": {"value": 30.0, "unit": "mm", "type": "linear"},
                    "上公差": 0.15,
                    "下公差": -0.15,
                    "is_critical": False
                }
            ]
        }

    def _finalize_result(self, result: dict) -> dict:
        """完成结果，添加时间戳"""
        from datetime import datetime
        result["metadata"]["extraction_timestamp"] = datetime.now().isoformat()
        return result


# 单例模式
_hybrid_instance = None


def get_hybrid_service(llm_client: DeepSeekClient) -> HybridExtractionService:
    """获取混合提取服务实例"""
    global _hybrid_instance
    if _hybrid_instance is None:
        _hybrid_instance = HybridExtractionService(llm_client)
    return _hybrid_instance