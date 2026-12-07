/**
 * 超时问题实用解决方案
 * 针对示例4等复杂图纸的超时问题
 */

import { extractionApi } from '@/api/extraction'

/**
 * 智能提取策略 - 根据文件大小自动选择最佳策略
 */
export async function smartExtractWithRetry(file: File, options?: any) {
  const fileSize = file.size / (1024 * 1024) // MB

  console.log(`文件大小: ${fileSize.toFixed(2)}MB`)

  // 策略选择逻辑
  let strategy = 'llm_only'

  if (fileSize > 1) {
    // 大文件（>1MB）：使用快速模式
    strategy = 'llm_fast'
    console.log('使用快速模式（大文件）')
  } else if (fileSize > 0.5) {
    // 中等文件：使用LLM优先
    strategy = 'llm_priority'
    console.log('使用LLM优先模式')
  }

  // 第一次尝试
  try {
    console.log(`第一次提取尝试: ${strategy}`)
    const result = await extractionApi.extractInfo(file, { mode: strategy })
    return result
  } catch (error: any) {
    console.log(`第一次尝试失败: ${error.message}`)

    // 降级策略
    if (strategy !== 'llm_fast') {
      console.log('降级到快速模式...')
      try {
        const fastResult = await extractionApi.extractInfo(file, { mode: 'llm_fast' }, undefined, undefined)
        return fastResult
      } catch (fastError: any) {
        console.log(`快速模式也失败: ${fastError.message}`)

        // 最后的降级：只提取尺寸数据
        console.log('降级到只提取尺寸数据...')
        return await extractDimensionsOnly(file)
      }
    }

    throw error
  }
}

/**
 * 只提取尺寸数据 - 最小化方案
 */
async function extractDimensionsOnly(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('strategy', 'llm_fast')

  // 使用较短的超时时间
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 60000) // 60秒

  try {
    const response = await fetch('http://localhost:8000/api/extract', {
      method: 'POST',
      body: formData,
      signal: controller.signal
    })

    clearTimeout(timeoutId)

    if (response.ok) {
      const result = await response.json()
      const extractedData = result.extracted_data || result

      // 只返回尺寸数据
      return {
        extracted_data: {
          metadata: extractedData.metadata || {},
          dimensions: extractedData.dimensions || { table_headers: [], rows: [] },
          material_coating: {}, // 清空其他数据
          technical_requirements: [],
          drawing_info: {}
        }
      }
    }

    throw new Error('提取失败')
  } catch (error: any) {
    clearTimeout(timeoutId)
    throw error
  }
}

/**
 * 分批处理大文件
 */
export async function batchProcessFiles(files: File[], onProgress?: (current: number, total: number) => void) {
  const results = []
  const total = files.length

  for (let i = 0; i < total; i++) {
    const file = files[i]
    console.log(`处理文件 ${i + 1}/${total}: ${file.name}`)

    if (onProgress) {
      onProgress(i + 1, total)
    }

    try {
      // 使用智能提取
      const result = await smartExtractWithRetry(file)
      results.push({ file: file.name, success: true, data: result })
    } catch (error: any) {
      console.error(`文件 ${file.name} 处理失败: ${error.message}`)
      results.push({ file: file.name, success: false, error: error.message })
    }

    // 避免API过载，每个文件之间等待2秒
    if (i < total - 1) {
      await new Promise(resolve => setTimeout(resolve, 2000))
    }
  }

  return results
}

/**
 * 获取超时配置建议
 */
export function getTimeoutConfig(fileSize: number) {
  if (fileSize < 0.5) {
    return { timeout: 120000, strategy: 'llm_only' } // 2分钟
  } else if (fileSize < 1) {
    return { timeout: 180000, strategy: 'llm_priority' } // 3分钟
  } else {
    return { timeout: 90000, strategy: 'llm_fast' } // 90秒，快速模式
  }
}