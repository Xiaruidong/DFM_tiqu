"""
数据模型定义
"""
from pydantic import BaseModel, Field
from typing import Optional, List


class DimensionStandard(BaseModel):
    value: float
    unit: str
    type: str = "linear"
    symbol: Optional[str] = None


class DimensionRow(BaseModel):
    序号: int
    尺寸标准: DimensionStandard
    上公差: float
    下公差: float
    is_critical: bool = False


class Dimensions(BaseModel):
    table_headers: List[str] = []
    rows: List[DimensionRow] = []


class CoatingThickness(BaseModel):
    min: float
    max: float
    unit: str


class Coating(BaseModel):
    type: str
    thickness: CoatingThickness


class MagneticProperty(BaseModel):
    min: Optional[float] = None
    max: Optional[float] = None
    value: Optional[float] = None
    unit: Optional[str] = None
    operator: Optional[str] = None


class Material(BaseModel):
    grade: str
    Br: MagneticProperty
    Hcj: Optional[MagneticProperty] = None


class MaterialCoating(BaseModel):
    镀层: Coating
    材料: Material


class TestCondition(BaseModel):
    温度: Optional[float] = None
    温度单位: Optional[str] = None
    时间: Optional[float] = None
    时间单位: Optional[str] = None


class TestStandard(BaseModel):
    类型: Optional[str] = None
    阈值: Optional[float] = None
    单位: Optional[str] = None
    比较: Optional[str] = None


class TechnicalRequirement(BaseModel):
    序号: int
    内容: str
    类别: str
    条件: Optional[TestCondition] = None
    标准: Optional[TestStandard] = None


class DrawingInfo(BaseModel):
    客户名称: Optional[str] = None
    零件编号: Optional[str] = None


class Metadata(BaseModel):
    document_type: Optional[str] = None
    extraction_timestamp: Optional[str] = None
    confidence_score: float = 0.0
    total_pages: Optional[int] = None
    processed_pages: Optional[int] = None


class ExtractionResult(BaseModel):
    extracted_data: Optional[dict] = None
    metadata: Optional[Metadata] = None
    dimensions: Optional[Dimensions] = None
    material_coating: Optional[MaterialCoating] = None
    technical_requirements: Optional[List[TechnicalRequirement]] = None
    drawing_info: Optional[DrawingInfo] = None
