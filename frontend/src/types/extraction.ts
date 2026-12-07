/**
 * 工程图纸信息提取相关的类型定义
 */

/**
 * 尺寸标准信息
 */
export interface DimensionStandard {
  value: number
  unit: string
  type: 'linear' | 'angular' | 'diameter' | 'other'
  symbol?: string  // 如 ⌀
}

/**
 * 尺寸行数据
 */
export interface DimensionRow {
  序号: number
  尺寸标准: DimensionStandard
  上公差: number
  下公差: number
  is_critical?: boolean  // 是否为重点尺寸（☆标记）
}

/**
 * 尺寸信息表格
 */
export interface Dimensions {
  table_headers: string[]
  rows: DimensionRow[]
}

/**
 * 镀层厚度信息
 */
export interface CoatingThickness {
  min: number
  max: number
  unit: string
}

/**
 * 镀层信息
 */
export interface Coating {
  type: string
  thickness: CoatingThickness
}

/**
 * 磁性能参数
 */
export interface MagneticProperty {
  min?: number
  max?: number
  value?: number
  unit?: string
  operator?: string  // ≥, ≤, =
}

/**
 * 材料信息
 */
export interface Material {
  grade: string
  Br: MagneticProperty  // 剩磁
  Hcj?: MagneticProperty  // 矫顽力
  [key: string]: any  // 其他参数
}

/**
 * 材料与镀层信息
 */
export interface MaterialCoating {
  镀层: Coating
  材料: Material
}

/**
 * 测试条件
 */
export interface TestCondition {
  温度?: number
  温度单位?: string
  时间?: number
  时间单位?: string
  其他?: Record<string, any>
}

/**
 * 测试标准
 */
export interface TestStandard {
  类型?: string
  阈值?: number
  单位?: string
  比较?: string
}

/**
 * 技术要求项
 */
export interface TechnicalRequirement {
  序号: number
  内容: string
  类别: string
  条件?: TestCondition
  标准?: TestStandard
}

/**
 * 图纸信息
 */
export interface DrawingInfo {
  客户名称?: string
  零件编号?: string
  [key: string]: any
}

/**
 * 页面元数据
 */
export interface PageMetadata {
  page_number?: number
  document_type?: string
  confidence_score?: number
  extraction_timestamp?: string
  image_path?: string
  [key: string]: any
}

/**
 * 页面数据（用于多页PDF）
 */
export interface PageData {
  metadata: PageMetadata
  dimensions?: Dimensions
  material_coating?: MaterialCoating
  technical_requirements?: TechnicalRequirement[]
  drawing_info?: DrawingInfo
  [key: string]: any
}

/**
 * 全局元数据
 */
export interface GlobalMetadata {
  document_type?: string
  extraction_timestamp?: string
  confidence_score?: number
  total_pages?: number
  processed_pages?: number
  pages?: PageData[]
  [key: string]: any
}

/**
 * 完整的提取数据结构
 */
export interface ExtractedData {
  extracted_data?: {
    metadata?: GlobalMetadata
    dimensions?: Dimensions
    material_coating?: MaterialCoating
    technical_requirements?: TechnicalRequirement[]
    drawing_info?: DrawingInfo
    [key: string]: any
  }
  // 兼容直接返回数据结构
  metadata?: GlobalMetadata
  dimensions?: Dimensions
  material_coating?: MaterialCoating
  technical_requirements?: TechnicalRequirement[]
  drawing_info?: DrawingInfo
  [key: string]: any
}

/**
 * 提取选项
 */
export interface ExtractionOptions {
  mode?: 'standard' | 'detailed' | 'fast'
  pdfOptions?: {
    processAllPages?: boolean
    highQuality?: boolean
    dpi?: number
  }
}

/**
 * API响应基础结构
 */
export interface ApiResponse<T = any> {
  code?: number
  message?: string
  data?: T
}

/**
 * 文件上传响应
 */
export interface UploadResponse {
  success: boolean
  message?: string
  data?: ExtractedData
}

/**
 * 系统配置
 */
export interface SystemConfig {
  supported_formats: string[]
  max_file_size: number
  api_version: string
  features: {
    pdf_support: boolean
    multi_page: boolean
    batch_processing: boolean
  }
}

/**
 * 健康检查响应
 */
export interface HealthCheckResponse {
  status: string
  service: string
  version?: string
  timestamp?: string
}
