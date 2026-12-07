/**
 * 工程图纸信息提取 API（支持并发优化和快速模式）
 */
import axios from 'axios'
import type { ExtractedData, ExtractionOptions } from '@/types/extraction'

// 创建axios实例
const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  timeout: 0, // 不限制超时，由后端SSE流控制
  headers: {
    'Content-Type': 'multipart/form-data'
  }
})

// 请求拦截器
apiClient.interceptors.request.use(
  (config) => {
    // 可以在这里添加token等认证信息
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 响应拦截器
apiClient.interceptors.response.use(
  (response) => {
    return response.data
  },
  (error) => {
    // 统一错误处理
    const message = error.response?.data?.detail || error.message || '请求失败'
    return Promise.reject(new Error(message))
  }
)

/**
 * 文件信息提取
 * @param file 要提取的文件（图片或PDF）
 * @param options 提取选项
 * @returns 提取的结构化数据
 */
export async function extractInfo(
  file: File,
  options?: ExtractionOptions
): Promise<ExtractedData> {
  const formData = new FormData()
  formData.append('file', file)

  if (options) {
    // 添加提取策略参数
    if (options.mode) {
      formData.append('strategy', options.mode)
    }
    if ((options as any).confirmedDims) {
      formData.append('confirmed_dims', (options as any).confirmedDims)
    }
    if (options.pdfOptions) {
      formData.append('pdf_options', JSON.stringify(options.pdfOptions))
    }
  }

  return apiClient.post('/api/extract', formData)
}

/**
 * 流式文件信息提取（实时返回进度）
 * @param file 要提取的文件（图片或PDF）
 * @param options 提取选项
 * @param onProgress 进度回调函数
 * @returns 提取的结构化数据
 */
export async function extractInfoStream(
  file: File,
  options?: ExtractionOptions,
  abortController?: AbortController,
  onProgress?: (event: { type: string; data: any }) => void
): Promise<ExtractedData> {
  const formData = new FormData()
  formData.append('file', file)

  if (options) {
    // 添加提取策略参数
    if (options.mode) {
      formData.append('strategy', options.mode)
    }
    if (options.pdfOptions) {
      formData.append('pdf_options', JSON.stringify(options.pdfOptions))
    }
  }

  return new Promise((resolve, reject) => {
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

    // 不设置超时限制，AI处理时间由后端控制，用户可通过"停止提取"按钮手动中断
    const controller = abortController || new AbortController()

    fetch(`${baseUrl}/api/extract-stream`, {
      method: 'POST',
      body: formData,
      signal: controller.signal,
      headers: {
        // 不设置Content-Type，让浏览器自动设置multipart/form-data边界
      }
    }).then(async (response) => {
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const reader = response.body?.getReader()
      if (!reader) {
        throw new Error('Response body is not readable')
      }

      const decoder = new TextDecoder()
      let buffer = ''
      let finalResult: ExtractedData | null = null

      while (true) {
        const { done, value } = await reader.read()

        if (done) break

        // 解码新收到的数据
        const chunk = decoder.decode(value, { stream: true })
        buffer += chunk

        // 处理完整的SSE事件
        const events = buffer.split('\n\n')
        buffer = events.pop() || '' // 保留不完整的事件

        for (const event of events) {
          if (!event.trim()) continue

          const parsedEvent = parseSSEEvent(event)
          if (parsedEvent && onProgress) {
            onProgress(parsedEvent)

            if (parsedEvent.type === 'complete') {
              finalResult = parsedEvent.data
            } else if (parsedEvent.type === 'error') {
              reject(new Error(parsedEvent.data.error || '提取失败'))
              return
            }
          }
        }
      }

      // 如果有最终结果，使用它；否则使用空结果
      resolve(finalResult || {
        extracted_data: {
          metadata: { document_type: '工程图纸', extraction_timestamp: new Date().toISOString(), confidence_score: 0 },
          dimensions: { table_headers: ["序号", "尺寸", "上公差", "下公差"], rows: [] },
          material_coating: { 镀层: {}, 材料: {} },
          technical_requirements: [],
          drawing_info: { 客户名称: "", 零件编号: "" }
        }
      })

    }).catch((error) => {
      if (error.name === 'AbortError') {
        reject(new Error('用户取消提取'))
      } else {
        reject(error)
      }
    })
  })
}

/**
 * 解析单个SSE事件
 */
function parseSSEEvent(eventText: string): { type: string; data: any } | null {
  const lines = eventText.split('\n')
  let eventType = 'message'
  let eventData = ''

  for (const line of lines) {
    if (line.startsWith('event:')) {
      eventType = line.substring(7).trim()
    } else if (line.startsWith('data:')) {
      eventData = line.substring(6).trim()
    }
  }

  if (!eventData) return null

  try {
    const data = JSON.parse(eventData)
    return { type: eventType, data }
  } catch (e) {
    return { type: eventType, data: eventData }
  }
}

/**
 * 健康检查
 * @returns 系统状态和HTTP状态码
 */
export async function healthCheck(): Promise<{ status: string; service: string; httpStatus?: number }> {
  const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
    timeout: 5000
  })
  const response = await api.get('/api/health')
  return {
    ...response.data,
    httpStatus: response.status
  }
}

/**
 * 获取系统配置信息
 * @returns 系统配置
 */
export async function getSystemConfig(): Promise<{
  supported_formats: string[]
  max_file_size: number
  api_version: string
}> {
  const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
    timeout: 5000
  })
  return api.get('/api/config')
}

/**
 * 快速尺寸提取 - 专治超时问题
 * @param file 要提取的文件（图片或PDF）
 * @param onProgress 进度回调函数
 * @returns 提取的结构化数据
 *
 * 特点：
 * - 只提取尺寸数据（最关键信息）
 * - 单次AI调用，20-30秒完成
 * - 适用于复杂图纸，避免超时
 */
export async function extractDimensionsFast(
  file: File,
  onProgress?: (event: { type: string; data: any }) => void
): Promise<ExtractedData> {
  const formData = new FormData()
  formData.append('file', file)

  return new Promise((resolve, reject) => {
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

    // 不设置超时限制
    fetch(`${baseUrl}/api/extract-fast`, {
      method: 'POST',
      body: formData
    }).then(async (response) => {
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const result = await response.json()

      if (onProgress) {
        onProgress({ type: 'complete', data: result })
      }

      resolve(result.extracted_data || result)
    }).catch((error) => {
      reject(error)
    })
  })
}

/**
 * 获取历史任务列表
 * @returns 历史任务摘要列表
 */
export async function getHistoryList(): Promise<HistoryListItem[]> {
  const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
    timeout: 10000
  })
  const response = await api.get('/api/history')
  return response.data
}

/**
 * 获取历史任务详情
 * @param taskId 任务ID
 * @returns 完整提取结果
 */
export async function getHistoryDetail(taskId: string): Promise<HistoryRecord> {
  const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
    timeout: 10000
  })
  const response = await api.get(`/api/history/${taskId}`)
  return response.data
}

/**
 * 删除历史任务
 * @param taskId 任务ID
 */
export async function deleteHistory(taskId: string): Promise<void> {
  const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
    timeout: 10000
  })
  await api.delete(`/api/history/${taskId}`)
}

export interface HistoryListItem {
  id: string
  filename: string
  strategy: string
  created_at: string
  summary: {
    dimension_count: number
    requirement_count: number
    has_material: boolean
    page_count?: number
  }
}

export interface HistoryRecord {
  id: string
  filename: string
  strategy: string
  created_at: string
  extracted_data: any
}

export const extractionApi = {
  extractInfo,
  extractInfoStream,
  extractDimensionsFast, // 新增快速提取方法
  healthCheck,
  getSystemConfig,
  getHistoryList,
  getHistoryDetail,
  deleteHistory
}

/* ==================== 符号级高精度提取（带圈序号双问法） ==================== */

export interface CalloutRow {
  序号: number
  标注原文: string
  尺寸标准: { value: number | string | null; unit: string; type: string }
  上公差: number | null
  下公差: number | null
  is_critical: boolean
  page: number
  box_pt: number[]
  symbol_crop: string
  dim_crop: string
  digit_votes: Record<string, number>
  dim_votes: number
  low_confidence: boolean
}

export interface CalloutResult {
  task_id: string
  annotated_images: string[]
  rows: CalloutRow[]
  stats: { symbols: number; calls: number; failed_calls: number }
  elapsed_seconds: number
  source_file: string
}

export async function extractCallouts(file: File): Promise<CalloutResult> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
  const fd = new FormData()
  fd.append('file', file)
  const resp = await fetch(`${baseUrl}/api/extract-callouts`, { method: 'POST', body: fd })
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: resp.statusText }))
    throw new Error(err.detail || '符号级提取失败')
  }
  return resp.json()
}

export function assetUrl(path: string): string {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
  return baseUrl + path
}

/* 流式符号级提取：检测完成即回调 onEvent('detected')，随后 progress/digits，最终 result */
export function extractCalloutsStream(
  file: File,
  onEvent: (event: string, data: any) => void
): Promise<void> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
  const fd = new FormData()
  fd.append('file', file)
  return (async () => {
    const resp = await fetch(`${baseUrl}/api/extract-callouts-stream`, { method: 'POST', body: fd })
    if (!resp.ok || !resp.body) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(err.detail || '流式提取失败')
    }
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const parts = buf.split('\n\n')
      buf = parts.pop() || ''
      for (const part of parts) {
        let evt = 'message'
        let data = ''
        for (const line of part.split('\n')) {
          if (line.startsWith('event:')) evt = line.slice(6).trim()
          else if (line.startsWith('data:')) data += line.slice(5).trim()
        }
        if (data) {
          try { onEvent(evt, JSON.parse(data)) } catch { /* 忽略非JSON */ }
        }
      }
    }
  })()
}

/* 符号级核对结果：保存到后端历史 / 查询最近一次 */
export async function saveCalloutConfirm(sourceFile: string, rows: any[]): Promise<{ task_id: string; saved_count: number }> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
  const resp = await fetch(`${baseUrl}/api/callouts/confirm`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source_file: sourceFile, rows })
  })
  if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).detail || '保存失败')
  return resp.json()
}

export async function getLatestCalloutConfirm(filename?: string): Promise<{ task_id?: string; filename?: string; created_at?: string; rows: any[] }> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
  const q = filename ? `?filename=${encodeURIComponent(filename)}` : ''
  const resp = await fetch(`${baseUrl}/api/callouts/latest${q}`)
  if (!resp.ok) return { rows: [] }
  return resp.json()
}
