"""
OCR服务模块
使用PaddleOCR进行表格识别和文本提取
"""
from paddleocr import PaddleOCR
import numpy as np
from PIL import Image
import io
from typing import List, Dict, Optional
import logging
import threading
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TimeoutError(Exception):
    """超时异常"""
    pass


def run_with_timeout(func, timeout_seconds=60):
    """
    跨平台超时执行函数

    Args:
        func: 要执行的函数
        timeout_seconds: 超时时间（秒）

    Returns:
        函数执行结果

    Raises:
        TimeoutError: 如果执行超时
    """
    result = [None]
    exception = [None]

    def target():
        try:
            result[0] = func()
        except Exception as e:
            exception[0] = e

    thread = threading.Thread(target=target)
    thread.daemon = True
    thread.start()

    thread.join(timeout_seconds)

    if thread.is_alive():
        logger.error(f"函数执行超时({timeout_seconds}秒)")
        raise TimeoutError(f"操作超时({timeout_seconds}秒)")

    if exception[0]:
        raise exception[0]

    return result[0]


class OCRService:
    def __init__(self, use_textline_orientation=True, lang='ch', timeout=60):
        """
        初始化OCR服务

        Args:
            use_textline_orientation: 是否使用文本方向识别
            lang: 语言 ('ch'中文, 'en'英文)
            timeout: 超时时间（秒）
        """
        self.timeout = timeout
        self.use_textline_orientation = use_textline_orientation
        self.lang = lang
        logger.info(f"正在初始化PaddleOCR，超时设置: {timeout}秒...")

        try:
            # 设置环境变量跳过网络检查
            import os
            os.environ['PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK'] = 'True'
            os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

            # 使用超时控制初始化
            def init_ocr():
                return PaddleOCR(
                    use_textline_orientation=use_textline_orientation,
                    lang=lang,
                    enable_mkldnn=False  # paddle 3.x mkldnn不兼容会报ConvertPirAttribute2RuntimeAttribute错
                )

            try:
                self.ocr = run_with_timeout(init_ocr, timeout)
                logger.info("PaddleOCR初始化完成")
            except TimeoutError:
                logger.error(f"PaddleOCR初始化超时({timeout}秒)")
                self.ocr = None
                raise
            except Exception as init_error:
                logger.error(f"PaddleOCR初始化失败: {init_error}")
                self.ocr = None
                raise

        except Exception as e:
            logger.error(f"OCR服务初始化失败: {e}")
            self.ocr = None
            raise

    def extract_text_from_image(self, image_path: str) -> List[Dict]:
        """
        从图片中提取文本和位置信息

        Args:
            image_path: 图片路径

        Returns:
            包含文本框信息的列表，每个元素包含坐标和文本内容
        """
        if self.ocr is None:
            logger.error("OCR服务未初始化")
            return []

        try:
            logger.info(f"开始OCR识别: {image_path}，超时: {self.timeout}秒")

            # 使用超时控制OCR识别
            def ocr_extract():
                return self.ocr.ocr(image_path, cls=True)

            try:
                result = run_with_timeout(ocr_extract, self.timeout)
            except TimeoutError:
                logger.error(f"OCR识别超时({self.timeout}秒)")
                return []

            if not result or not result[0]:
                logger.warning("OCR未识别到任何文本")
                return []

            # 整理识别结果
            extracted_data = []
            for line in result[0]:
                box = line[0]  # 坐标
                text_info = line[1]  # (文本, 置信度)
                text = text_info[0]
                confidence = text_info[1]

                extracted_data.append({
                    'box': box,
                    'text': text,
                    'confidence': confidence
                })

            logger.info(f"🔍 OCR识别完成，提取了 {len(extracted_data)} 个文本块")
            # 打印前几个文本块用于调试
            for i, block in enumerate(extracted_data[:5]):
                logger.info(f"  文本块{i+1}: {block['text']}")

            return extracted_data

        except TimeoutError as te:
            logger.error(f"OCR识别超时: {te}")
            return []
        except Exception as e:
            logger.error(f"OCR识别失败: {e}")
            import traceback
            traceback.print_exc()
            return []

    def extract_table_structure(self, image_path: str) -> Dict:
        """
        尝试从图片中提取表格结构

        Args:
            image_path: 图片路径

        Returns:
            包含表格数据的字典
        """
        try:
            # 获取所有文本块
            text_blocks = self.extract_text_from_image(image_path)

            if not text_blocks:
                return {"tables": [], "raw_text": ""}

            # 按Y坐标排序，从上到下
            sorted_blocks = sorted(text_blocks, key=lambda x: min([point[1] for point in x['box']]))

            # 尝试识别表格结构
            tables = self._identify_tables(sorted_blocks)

            # 提取原始文本
            raw_text = "\n".join([block['text'] for block in sorted_blocks])

            return {
                "tables": tables,
                "raw_text": raw_text,
                "text_blocks": sorted_blocks
            }

        except Exception as e:
            logger.error(f"表格结构提取失败: {e}")
            return {"tables": [], "raw_text": "", "error": str(e)}

    def _identify_tables(self, text_blocks: List[Dict]) -> List[Dict]:
        """
        识别表格结构

        Args:
            text_blocks: 排序后的文本块

        Returns:
            识别出的表格列表
        """
        tables = []
        current_table = []
        last_y = None

        for block in text_blocks:
            # 获取文本块的中心Y坐标
            current_y = min([point[1] for point in block['box']])

            # 如果是第一行或者与上一行的距离较小，认为是同一行
            if last_y is None or abs(current_y - last_y) < 30:
                current_table.append(block)
            else:
                # 新的一行，保存当前表格
                if current_table:
                    table_data = self._parse_table_row(current_table)
                    if table_data:
                        tables.append(table_data)
                current_table = [block]

            last_y = current_y

        # 保存最后一个表格
        if current_table:
            table_data = self._parse_table_row(current_table)
            if table_data:
                tables.append(table_data)

        return tables

    def _parse_table_row(self, row_blocks: List[Dict]) -> Optional[Dict]:
        """
        解析表格行

        Args:
            row_blocks: 同一行的文本块

        Returns:
            解析后的行数据
        """
        if not row_blocks:
            return None

        # 按X坐标排序，从左到右
        sorted_blocks = sorted(row_blocks, key=lambda x: min([point[0] for point in x['box']]))

        # 提取文本内容
        texts = [block['text'] for block in sorted_blocks]

        # 判断是否可能是表格行（包含多个列）
        if len(texts) >= 2:
            return {
                "type": "table_row",
                "columns": texts,
                "full_text": " | ".join(texts)
            }
        else:
            return {
                "type": "text_line",
                "text": texts[0] if texts else ""
            }

    def extract_dimensions_from_ocr(self, image_path: str) -> Dict:
        """
        专门从OCR结果中提取尺寸数据

        Args:
            image_path: 图片路径

        Returns:
            包含尺寸数据的字典
        """
        try:
            logger.info("🔍 开始从OCR提取尺寸数据...")
            table_data = self.extract_table_structure(image_path)

            dimensions = {
                "table_headers": ["序号", "尺寸", "上公差", "下公差"],
                "rows": []
            }

            # 分析表格结构，寻找尺寸表格
            tables = table_data.get("tables", [])
            logger.info(f"识别到 {len(tables)} 个表格")

            for i, table in enumerate(tables):
                logger.info(f"表格{i+1}: {table.get('full_text', '')}")
                if self._is_dimension_table(table):
                    logger.info(f"✓ 发现尺寸表格，开始解析...")
                    parsed_data = self._parse_dimension_table(table)
                    if parsed_data:
                        if not dimensions["table_headers"] and parsed_data.get("headers"):
                            dimensions["table_headers"] = parsed_data["headers"]
                        dimensions["rows"].extend(parsed_data.get("rows", []))

            logger.info(f"🎯 尺寸数据提取完成，共 {len(dimensions['rows'])} 行")
            return dimensions

        except Exception as e:
            logger.error(f"尺寸数据提取失败: {e}")
            import traceback
            traceback.print_exc()
            return {"table_headers": [], "rows": []}

    def _is_dimension_table(self, table: Dict) -> bool:
        """
        判断是否是尺寸表格

        Args:
            table: 表格数据

        Returns:
            是否是尺寸表格
        """
        text = table.get("full_text", "").lower()

        # 检查是否包含尺寸相关的关键词
        dimension_keywords = ["序号", "尺寸", "公差", "mm", "°", "⌀", "Φ", "φ"]
        return any(keyword in text for keyword in dimension_keywords)

    def _parse_dimension_table(self, table: Dict) -> Dict:
        """
        解析尺寸表格

        Args:
            table: 表格数据

        Returns:
            解析后的尺寸数据
        """
        try:
            columns = table.get("columns", [])
            logger.info(f"🔍 解析表格列: {columns}")

            if len(columns) < 2:
                return {"headers": [], "rows": []}

            # 第一行通常是表头
            headers = columns

            # 如果表头包含尺寸相关关键词，认为是有效的尺寸表格
            if self._is_dimension_table(table):
                # 这里需要解析多行表格数据
                # 由于OCR识别的表格是逐行识别的，我们需要处理所有行

                # 从table_data的text_blocks中找出所有行数据
                # 这里简化处理，假设传入的table已经包含了解析好的列信息
                # 实际应用中需要更复杂的逻辑来处理多行表格

                logger.info(f"✓ 尺寸表格表头: {headers}")

                # 暂时返回表头，等待多行处理逻辑完善
                return {
                    "headers": headers,
                    "rows": []  # TODO: 需要实现多行表格解析
                }

            return {"headers": [], "rows": []}

        except Exception as e:
            logger.error(f"尺寸表格解析失败: {e}")
            import traceback
            traceback.print_exc()
            return {"headers": [], "rows": []}


# 单例模式，避免重复初始化
_ocr_instance = None


def get_ocr_service() -> OCRService:
    """获取OCR服务实例（单例模式）"""
    global _ocr_instance
    if _ocr_instance is None:
        _ocr_instance = OCRService()
    return _ocr_instance