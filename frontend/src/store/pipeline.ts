/**
 * 两步提取流程的跨页共享状态（内存级，刷新即失）：
 * 第一步：符号级高精度提取并核对保存 → 第二步：自动携带同文件进入信息提取
 */
import { ref } from 'vue'

export interface PipelineState {
  file: File | null
  confirmedCount: number
  savedAt: string
}

export const pipeline = ref<PipelineState>({ file: null, confirmedCount: 0, savedAt: '' })

export function setPipelineFile(file: File, confirmedCount: number) {
  pipeline.value = { file, confirmedCount, savedAt: new Date().toLocaleString() }
}

export function consumePipelineFile(): PipelineState | null {
  if (!pipeline.value.file) return null
  const st = { ...pipeline.value }
  pipeline.value = { file: null, confirmedCount: 0, savedAt: '' }
  return st
}
