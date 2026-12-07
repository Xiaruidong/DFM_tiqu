<template>
  <div class="extraction-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <h1 class="page-title">
        <el-icon class="title-icon"><Document /></el-icon>
        工程图纸信息提取系统
      </h1>
      <p class="page-subtitle">
        基于 DeepSeek AI 的智能图纸识别与结构化数据提取
      </p>
    </div>

    <!-- 主内容区域 -->
    <el-row :gutter="20" class="main-content">
      <!-- 左侧上传区域 -->
      <el-col :xs="24" :sm="24" :md="8" :lg="8" :xl="8">
        <el-card class="upload-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <el-icon><Upload /></el-icon>
              <span>文件上传</span>
            </div>
          </template>

          <!-- 文件类型选择 -->
          <el-radio-group v-model="fileType" class="file-type-selector" size="small">
            <el-radio-button value="image">图片格式</el-radio-button>
            <el-radio-button value="pdf">PDF格式</el-radio-button>
          </el-radio-group>

          <!-- 上传组件 -->
          <el-upload
            ref="uploadRef"
            class="upload-area"
            drag
            :action="uploadUrl"
            :auto-upload="false"
            :on-change="handleFileChange"
            :on-exceed="handleExceed"
            :limit="1"
            :accept="acceptedFileTypes"
            :show-file-list="false"
          >
            <div class="upload-content">
              <el-icon class="upload-icon"><UploadFilled /></el-icon>
              <div class="upload-text">
                拖拽文件到此处或 <em>点击选择</em>
              </div>
              <div class="upload-tip">
                支持 {{ acceptedFileTypesDisplay }} 格式
              </div>
            </div>
          </el-upload>

          <!-- 已选文件信息 -->
          <div v-if="selectedFile" class="file-info">
            <el-alert type="success" :closable="false" show-icon>
              <template #title>
                已选择：{{ selectedFile.name }}
                <span class="file-size">({{ formatFileSize(selectedFile.size) }})</span>
              </template>
            </el-alert>

            <!-- 图片预览 -->
            <div v-if="previewUrl" class="image-preview">
              <div class="preview-header">
                <span>文件预览</span>
                <el-button size="small" type="primary" @click="clearPreview">
                  清除预览
                </el-button>
              </div>
              <div class="preview-content">
                <img
                  v-if="isImage"
                  :src="previewUrl"
                  alt="预览图片"
                  class="preview-image"
                  @load="handleImageLoad"
                  @error="handleImageError"
                />
                <div v-else class="pdf-preview">
                  <el-icon><Document /></el-icon>
                  <p>PDF文件预览</p>
                  <p class="pdf-filename">{{ selectedFile.name }}</p>
                </div>
              </div>
            </div>
          </div>

          <!-- 提取按钮组 -->
          <div class="extract-button-group">
            <el-button
              type="primary"
              size="large"
              :loading="extracting"
              :disabled="!selectedFile || isStopping"
              @click="handleExtract"
              class="extract-button"
            >
              <template #icon>
                <el-icon><MagicStick /></el-icon>
              </template>
              {{ extracting && !isStopping ? 'AI正在提取中...' : (isStopping ? '停止中...' : '开始提取信息') }}
            </el-button>

            <el-button
              v-if="extracting && !isStopping"
              type="danger"
              size="large"
              @click="handleStopExtraction"
              class="stop-button"
            >
              <template #icon>
                <el-icon><Close /></el-icon>
              </template>
              停止提取
            </el-button>
          </div>

          <!-- 高级选项 -->
          <el-divider>高级选项</el-divider>

          <el-form label-position="top" size="small">
            <el-form-item label="提取模式">
              <el-select v-model="extractionMode" placeholder="选择提取模式" style="width: 100%">
                <el-option label="AI智能提取（推荐）" value="llm_only" />
                <el-option label="OCR优先（快速+成本优化）" value="ocr_priority" />
                <el-option label="AI优先（高质量）" value="llm_priority" />
                <el-option label="纯OCR快速提取" value="ocr_only" />
              </el-select>
              <div class="mode-description">
                <small v-if="extractionMode === 'llm_only'">DeepSeek AI深度理解，高质量提取</small>
                <small v-else-if="extractionMode === 'ocr_priority'">OCR快速提取，AI辅助补充，节省成本</small>
                <small v-else-if="extractionMode === 'llm_priority'">AI主要提取，OCR补充表格细节</small>
                <small v-else-if="extractionMode === 'ocr_only'">纯OCR提取，最快速度，最低成本</small>
              </div>
            </el-form-item>

            <el-form-item v-if="fileType === 'pdf'" label="PDF处理选项">
              <el-checkbox v-model="pdfOptions.processAllPages">处理所有页面</el-checkbox>
              <br>
              <el-checkbox v-model="pdfOptions.highQuality">高质量转换（较慢）</el-checkbox>
            </el-form-item>
          </el-form>
        </el-card>

        <!-- 系统状态 -->
        <el-card class="status-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <el-icon><Monitor /></el-icon>
              <span>系统状态</span>
            </div>
          </template>

          <el-descriptions :column="1" border size="small">
            <el-descriptions-item label="API状态">
              <el-tag :type="apiStatus.type">{{ apiStatus.text }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="HTTP状态码">
              <el-tag :type="apiStatus.type">{{ apiStatus.httpStatus }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="模型版本">
              DeepSeek V4 Flash Vision
            </el-descriptions-item>
            <el-descriptions-item label="支持格式">
              PNG, JPG, PDF
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>

      <!-- 右侧结果展示区域 -->
      <el-col :xs="24" :sm="24" :md="16" :lg="16" :xl="16">
        <el-card
          v-if="!extractedData"
          class="empty-card"
          shadow="hover"
        >
          <el-empty description="暂无提取结果">
            <template #image>
              <el-icon class="empty-icon"><Files /></el-icon>
            </template>
            <el-text type="info">
              上传图纸文件，AI将自动提取结构化信息
            </el-text>
          </el-empty>
        </el-card>

        <el-card
          v-else
          class="result-card"
          shadow="hover"
        >
          <template #header>
            <div class="card-header result-header">
              <div>
                <el-icon><DocumentChecked /></el-icon>
                <span>提取结果</span>
              </div>
              <div class="result-actions">
                <el-button
                  type="primary"
                  size="small"
                  @click="exportTable"
                  :icon="Grid"
                >
                  导出表格
                </el-button>
                <el-button
                  type="success"
                  size="small"
                  @click="exportJSON"
                  :icon="Download"
                >
                  导出JSON
                </el-button>
                <el-button
                  type="info"
                  size="small"
                  @click="clearResults"
                  :icon="Delete"
                >
                  清除结果
                </el-button>
              </div>
            </div>
          </template>

          <!-- 结果概览 -->
          <div class="result-overview">
            <!-- 处理中状态提示 -->
            <el-alert
              v-if="extractedData.extracted_data?.metadata?.processing_status === 'processing' || extractedData.extracted_data?.metadata?.processing_status === 'started'"
              type="info"
              :closable="false"
              show-icon
              style="margin-bottom: 16px"
            >
              <template #title>
                <div style="display: flex; align-items: center; gap: 12px">
                  <el-icon class="is-loading" :size="20"><Loading /></el-icon>
                  <span>AI正在提取信息，请稍候...</span>
                </div>
              </template>
              <template #default>
                <div style="margin-top: 8px; font-size: 12px; color: #606266">
                  <p>正在使用 {{ extractionMode === 'llm_only' ? 'DeepSeek AI' : extractionMode }} 模式分析图纸</p>
                  <p>文件：{{ selectedFile?.name }} ({{ formatFileSize(selectedFile?.size || 0) }})</p>
                </div>
              </template>
            </el-alert>

            <el-row :gutter="16">
              <el-col :span="6">
                <div class="overview-item">
                  <div class="overview-label">文档类型</div>
                  <el-tag size="large">{{ extractedData.extracted_data?.metadata?.document_type || '工程图纸' }}</el-tag>
                </div>
              </el-col>
              <el-col :span="6">
                <div class="overview-item">
                  <div class="overview-label">置信度</div>
                  <el-tag
                    size="large"
                    :type="getConfidenceType(extractedData.extracted_data?.metadata?.confidence_score)"
                  >
                    {{ ((extractedData.extracted_data?.metadata?.confidence_score || 0) * 100).toFixed(1) }}%
                  </el-tag>
                </div>
              </el-col>
              <el-col v-if="extractedData.extracted_data?.metadata?.total_pages" :span="6">
                <div class="overview-item">
                  <div class="overview-label">PDF页数</div>
                  <el-tag size="large" type="info">{{ extractedData.extracted_data?.metadata?.total_pages }}页</el-tag>
                </div>
              </el-col>
              <el-col v-if="extractedData.extracted_data?.metadata?.processed_pages" :span="6">
                <div class="overview-item">
                  <div class="overview-label">已处理</div>
                  <el-tag size="large" type="success">{{ extractedData.extracted_data?.metadata?.processed_pages }}页</el-tag>
                </div>
              </el-col>
            </el-row>
          </div>

          <!-- 多页PDF标签页 -->
          <el-tabs
            v-if="extractedData.extracted_data?.metadata?.pages"
            type="border-card"
            class="content-tabs"
          >
            <el-tab-pane
              v-for="(page, index) in extractedData.extracted_data.metadata.pages"
              :key="index"
              :label="`第 ${page.metadata?.page_number} 页`"
            >
              <PageContent :content="page" />
            </el-tab-pane>
          </el-tabs>

          <!-- 单页内容 -->
          <div v-else class="content-tabs">
            <PageContent :content="extractedData.extracted_data" />
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { ElMessage, ElNotification } from 'element-plus'
import {
  Upload, UploadFilled, Document, DocumentChecked, Download, Delete,
  MagicStick, Monitor, Files, Grid, Close, Loading
} from '@element-plus/icons-vue'
import type { UploadFile, UploadInstance } from 'element-plus'
import { extractionApi, getLatestCalloutConfirm } from '@/api/extraction'
import { consumePipelineFile } from '@/store/pipeline'
import { useRoute } from 'vue-router'
import type { ExtractedData, PageData } from '@/types/extraction'
import PageContent from '@/components/PageContent.vue'

// 文件处理
const uploadRef = ref<UploadInstance>()
const selectedFile = ref<File | null>(null)
const fileType = ref<'image' | 'pdf'>('image')
const extracting = ref(false)
const isStopping = ref(false)  // 是否正在停止
const previewUrl = ref<string | null>(null)

// 用于存储当前的EventSource和AbortController
let currentEventSource: EventSource | null = null
let currentAbortController: AbortController | null = null

// 提取选项
const extractionMode = ref('llm_only')
const pdfOptions = ref({
  processAllPages: true,
  highQuality: false
})

// 结果数据
const extractedData = ref<any>(null)
// 两步流程：第一步核对过的尺寸行。存在时，第二步期间尺寸表直接显示它，模型step1结果不覆盖
const calloutConfirmedRows = ref<any[] | null>(null)

// 系统状态
const apiStatus = ref({
  type: 'success' as const,
  text: '正常',
  httpStatus: 200
})

// 计算属性
const uploadUrl = computed(() => '/api/extract')

const acceptedFileTypes = computed(() => {
  return fileType.value === 'image'
    ? 'image/png,image/jpeg,image/jpg'
    : '.pdf,application/pdf'
})

const acceptedFileTypesDisplay = computed(() => {
  return fileType.value === 'image'
    ? 'PNG, JPG'
    : 'PDF'
})

const isImage = computed(() => {
  return selectedFile.value && selectedFile.value.type.startsWith('image/')
})

// 初始化
// 两步流程第二步：来自符号级核对页的文件自动载入并开始提取
const tryConsumePipeline = async () => {
  const st = consumePipelineFile()
  if (!st?.file) return
  if (extracting.value) {
    ElMessage.warning('当前已有提取任务进行中，请先完成或停止')
    return
  }
  selectedFile.value = st.file
  if (st.file.type.startsWith('image/')) {
    previewUrl.value = URL.createObjectURL(st.file)
  }
  // 立即载入第一步核对结果填充尺寸表（不等第二步提取完成）
  try {
    const pre = await getLatestCalloutConfirm(st.file.name)
    if (pre?.rows?.length) {
      calloutConfirmedRows.value = pre.rows
      ElMessage.success(`已显示第一步核对的 ${pre.rows.length} 行尺寸；第二步将补充材料/镀层/技术要求`)
    }
  } catch { /* 查询失败不阻塞 */ }
  ElMessage.success(`第二步：已自动载入「${st.file.name}」（第一步已核对 ${st.confirmedCount} 行尺寸），开始完整信息提取...`)
  setTimeout(() => handleExtract(true), 600)
}

onMounted(async () => {
  await checkApiStatus()
  tryConsumePipeline()
})

// 页面已挂载时再次进入（路由复用组件不触发onMounted），监听路由补触发
const route = useRoute()
watch(() => route.path, (p) => {
  if (p === '/extraction') nextTick(() => tryConsumePipeline())
})

// 方法
const checkApiStatus = async () => {
  try {
    console.log('正在检查API状态...')
    const result = await extractionApi.healthCheck()
    console.log('API健康检查结果:', result)
    const httpStatus = result.httpStatus || 200
    console.log('HTTP状态码:', httpStatus)
    apiStatus.value = {
      type: 'success',
      text: `正常 (${httpStatus})`,
      httpStatus: httpStatus
    }
    console.log('更新后的apiStatus:', apiStatus.value)
  } catch (error: any) {
    console.log('API健康检查错误:', error)
    const httpStatus = error.response?.status || '连接失败'
    apiStatus.value = {
      type: 'danger',
      text: `异常 (${httpStatus})`,
      httpStatus: httpStatus
    }
    ElMessage.error('后端服务连接失败，请检查服务是否启动')
  }
}

const handleFileChange = (file: UploadFile) => {
  if (file.raw) {
    selectedFile.value = file.raw

    // 创建预览URL
    if (file.raw.type.startsWith('image/')) {
      previewUrl.value = URL.createObjectURL(file.raw)
    } else if (file.raw.type === 'application/pdf') {
      // PDF文件显示图标预览
      previewUrl.value = null
    }

    ElMessage.success(`已选择文件：${file.name}`)
  }
}

const handleImageLoad = () => {
  console.log('图片预览加载成功')
}

const handleImageError = () => {
  ElMessage.error('图片预览加载失败')
  previewUrl.value = null
}

const clearPreview = () => {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = null
  }
  selectedFile.value = null
  uploadRef.value?.clearFiles()
  ElMessage.info('已清除预览')
}

const handleExceed = () => {
  ElMessage.warning('最多只能上传一个文件，请先删除已选文件')
}

const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

const handleExtract = async (fromPipeline = false) => {
  if (!selectedFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }

  extracting.value = true
  isStopping.value = false
  extractedData.value = null
  // 任意路径进入（含跳转）：一律按文件名查符号级核对结果，有则尺寸表直接预填第一步结果
  calloutConfirmedRows.value = null
  try {
    const pre = await getLatestCalloutConfirm(selectedFile.value?.name)
    if (pre?.rows?.length) {
      calloutConfirmedRows.value = pre.rows
      ElMessage.success(`已显示第一步核对的 ${pre.rows.length} 行尺寸；第二步将补充材料/镀层/技术要求`)
    } else if (fromPipeline) {
      console.warn('[两步流程] 未查到该文件的核对结果，按普通提取处理', selectedFile.value?.name)
    }
  } catch (err) {
    console.error('[核对结果查询失败]', err)
    if (fromPipeline) ElMessage.warning('核对结果查询失败，本次尺寸将使用模型识别结果')
  }

  try {
    ElMessage.info({
      message: 'AI正在提取信息，请稍候...',
      duration: 2000
    })

    // 立即设置初始数据显示状态，避免右侧页面空白
    extractedData.value = {
      extracted_data: {
        metadata: {
          document_type: '工程图纸',
          extraction_timestamp: new Date().toISOString(),
          confidence_score: 0,
          processing_status: 'processing'
        },
        dimensions: { table_headers: ["序号", "尺寸", "上公差", "下公差"], rows: calloutConfirmedRows.value ? [...calloutConfirmedRows.value] : [] },
        material_coating: { 镀层: {}, 材料: {} },
        technical_requirements: [],
        drawing_info: { 客户名称: "", 零件编号: "" }
      }
    }

    // 创建AbortController用于中断请求
    currentAbortController = new AbortController()

    // 使用流式API
    const result = await extractionApi.extractInfoStream(
      selectedFile.value,
      {
        mode: extractionMode.value,
        pdfOptions: pdfOptions.value,
        confirmedDims: calloutConfirmedRows.value ? JSON.stringify(calloutConfirmedRows.value) : undefined
      },
      currentAbortController,
      // 进度回调
      (event) => {
        console.log('收到进度事件:', event)

        if (event.type === 'start') {
          // 开始提取 - 确保有基础数据结构
          console.log('收到start事件，更新处理状态')
          if (!extractedData.value) {
            extractedData.value = {
              extracted_data: {
                metadata: {
                  document_type: '工程图纸',
                  extraction_timestamp: new Date().toISOString(),
                  confidence_score: 0,
                  processing_status: 'started'
                },
                dimensions: { table_headers: ["序号", "尺寸", "上公差", "下公差"], rows: calloutConfirmedRows.value ? [...calloutConfirmedRows.value] : [] },
                material_coating: { 镀层: {}, 材料: {} },
                technical_requirements: [],
                drawing_info: { 客户名称: "", 零件编号: "" }
              }
            }
          } else {
            // 更新状态为已开始
            extractedData.value.extracted_data.metadata.processing_status = 'started'
          }
        } else if (event.type === 'progress') {
          // 收到进度更新，逐步显示结果
          if (!extractedData.value) {
            extractedData.value = {
              extracted_data: {
                metadata: { document_type: '工程图纸', extraction_timestamp: new Date().toISOString(), confidence_score: 0 },
                dimensions: { table_headers: ["序号", "尺寸", "上公差", "下公差"], rows: calloutConfirmedRows.value ? [...calloutConfirmedRows.value] : [] },
                material_coating: { 镀层: {}, 材料: {} },
                technical_requirements: [],
                drawing_info: { 客户名称: "", 零件编号: "" }
              }
            }
          }

          const step = event.data.step
          const status = event.data.status
          const data = event.data.data

          if (status === 'complete') {
            // 步骤完成，更新对应的数据
            if (step === 'step1' && data.data) {
              // 尺寸数据完成（若有第一步核对结果则保留，不覆盖）
              if (!calloutConfirmedRows.value?.length) {
                extractedData.value.extracted_data.dimensions.rows = data.data
              }
            } else if (step === 'step2' && data.data) {
              // 材料数据完成
              extractedData.value.extracted_data.material_coating = data.data
            } else if (step === 'step3' && data.data) {
              // 技术要求完成
              extractedData.value.extracted_data.technical_requirements = data.data
            } else if (step === 'step4' && data.data) {
              // 图纸信息完成
              extractedData.value.extracted_data.drawing_info = data.data
            } else if (step.startsWith('page_')) {
              // PDF页面处理完成
              console.log(`PDF页面${step}处理完成`)
            }

            ElMessage.success({
              message: data.message || `${step} 完成`,
              duration: 1500
            })
          } else if (status === 'processing') {
            ElMessage.info({
              message: data.message || `${step} 处理中...`,
              duration: 1000
            })
          }
        } else if (event.type === 'complete') {
          // 全部完成
          extractedData.value = event.data
        } else if (event.type === 'error') {
          ElNotification.error({
            title: '提取错误',
            message: event.data.error || '未知错误',
            duration: 5000
          })
        }
      }
    )

    extractedData.value = result

    // 合入符号级核对过的尺寸表（若在"符号级高精度提取"页保存过核对结果）
    try {
      const saved = await getLatestCalloutConfirm(selectedFile.value?.name)
      if (saved?.rows?.length && result.extracted_data?.dimensions) {
        result.extracted_data.dimensions.rows = saved.rows
        result.extracted_data.dimensions.table_headers = ['序号', '尺寸', '上公差', '下公差', '标注原文']
        // PDF多页结构：数据展示走 metadata.pages[i].dimensions，同步替换（单零件图取第1页）
        const pages = result.extracted_data?.metadata?.pages
        if (Array.isArray(pages) && pages.length && pages[0]?.dimensions) {
          pages[0].dimensions.rows = saved.rows
          pages[0].dimensions.table_headers = ['序号', '尺寸', '上公差', '下公差', '标注原文']
        }
        ElNotification.info({
          title: '已合入符号级核对尺寸',
          message: `尺寸表已替换为符号级核对结果（${saved.rows.length} 行，来自 ${saved.filename || '未知文件'} @ ${saved.created_at || ''}）`,
          duration: 5000
        })
      }
    } catch { /* 忽略查询异常 */ }

    // 显示成功通知
    ElNotification.success({
      title: '提取完成',
      message: `成功提取 ${result.extracted_data?.metadata?.document_type || '工程图纸'} 信息`,
      duration: 3000
    })

  } catch (error: any) {
    ElNotification.error({
      title: '提取失败',
      message: error.response?.data?.detail || error.message || '未知错误',
      duration: 5000
    })
  } finally {
    extracting.value = false
    isStopping.value = false
    currentAbortController = null
  }
}

// 停止提取
const handleStopExtraction = async () => {
  if (!extracting.value || isStopping.value) {
    return
  }

  try {
    isStopping.value = true
    ElMessage.info({
      message: '正在停止提取...',
      duration: 1500
    })

    // 中断正在进行的请求
    if (currentAbortController) {
      currentAbortController.abort()
    }

    // 关闭EventSource连接
    if (currentEventSource) {
      currentEventSource.close()
      currentEventSource = null
    }

    ElMessage.warning({
      message: '✓ 提取已停止，成功节省token消耗',
      duration: 3000
    })
  } catch (error) {
    console.error('停止提取时出错:', error)
  } finally {
    extracting.value = false
    isStopping.value = false
    currentAbortController = null
    currentEventSource = null
  }
}

const getConfidenceType = (score?: number) => {
  if (!score) return 'info'
  if (score >= 0.9) return 'success'
  if (score >= 0.7) return 'warning'
  return 'danger'
}

const exportJSON = () => {
  if (!extractedData.value) return

  const json = JSON.stringify(extractedData.value, null, 2)
  const blob = new Blob([json], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `extraction-result-${Date.now()}.json`
  link.click()
  URL.revokeObjectURL(url)

  ElMessage.success('JSON导出成功！')
}

const exportTable = () => {
  if (!extractedData.value?.extracted_data) return

  // 创建CSV内容
  let csvContent = ''

  // 添加元数据
  csvContent += '=== 元数据 ===\n'
  csvContent += '项目,值\n'
  const metadata = extractedData.value.extracted_data.metadata || {}
  Object.entries(metadata).forEach(([key, value]) => {
    if (key !== 'pages' && typeof value !== 'object') {
      csvContent += `${key},${value}\n`
    }
  })

  // 添加尺寸信息
  if (extractedData.value.extracted_data.dimensions?.rows) {
    csvContent += '\n=== 尺寸信息 ===\n'
    csvContent += '序号,尺寸值,单位,类型,上公差,下公差,重点尺寸\n'
    extractedData.value.extracted_data.dimensions.rows.forEach((row: any) => {
      const symbol = row.尺寸标准?.symbol || ''
      const value = row.尺寸标准?.value || ''
      const unit = row.尺寸标准?.unit || ''
      const type = row.尺寸标准?.type || ''
      const upper = row.上公差 || ''
      const lower = row.下公差 || ''
      const critical = row.is_critical ? '是' : '否'
      csvContent += `${row.序号},${symbol}${value},${unit},${type},${upper},${lower},${critical}\n`
    })
  }

  // 添加材料信息
  if (extractedData.value.extracted_data.material_coating) {
    csvContent += '\n=== 材料信息 ===\n'
    csvContent += '项目,类型,值\n'
    const coating = extractedData.value.extracted_data.material_coating.镀层
    const material = extractedData.value.extracted_data.material_coating.材料

    if (coating) {
      csvContent += `镀层类型,,${coating.type}\n`
      if (coating.thickness) {
        csvContent += `镀层厚度,范围,${coating.thickness.min}-${coating.thickness.max} ${coating.thickness.unit}\n`
      }
    }

    if (material) {
      csvContent += `材料牌号,,${material.grade}\n`
      if (material.Br) {
        csvContent += `剩磁Br,范围,${material.Br.min}-${material.Br.max} ${material.Br.unit}\n`
      }
    }
  }

  // 添加技术要求
  if (extractedData.value.extracted_data.technical_requirements) {
    csvContent += '\n=== 技术要求 ===\n'
    csvContent += '序号,类别,内容\n'
    extractedData.value.extracted_data.technical_requirements.forEach((req: any) => {
      csvContent += `${req.序号},${req.类别},"${req.内容}"\n`
    })
  }

  // 创建Blob并下载
  const blob = new Blob(['﻿' + csvContent], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `extraction-table-${Date.now()}.csv`
  link.click()
  URL.revokeObjectURL(url)

  ElMessage.success('表格导出成功！')
}

const clearResults = () => {
  extractedData.value = null
  selectedFile.value = null
  clearPreview()
  ElMessage.info('已清除所有结果')
}
</script>

<style scoped>
.extraction-page {
  min-height: 100vh;
  background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
  padding: 24px;
}

.page-header {
  text-align: center;
  margin-bottom: 32px;
  padding: 24px 0;
  background: white;
  border-radius: 12px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);

  .page-title {
    font-size: 28px;
    font-weight: 600;
    color: #2c3e50;
    margin: 0 0 8px 0;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;

    .title-icon {
      font-size: 32px;
      color: #409eff;
    }
  }

  .page-subtitle {
    font-size: 16px;
    color: #606266;
    margin: 0;
  }
}

.main-content {
  max-width: 1400px;
  margin: 0 auto;
}

.card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 500;
}

.upload-card {
  margin-bottom: 20px;

  .file-type-selector {
    margin-bottom: 16px;
    width: 100%;
  }

  .upload-area {
    margin-bottom: 16px;

    :deep(.el-upload-dragger) {
      padding: 32px 20px;
      border: 2px dashed #409eff;
      border-radius: 8px;
      background: #f8fafc;
      transition: all 0.3s;

      &:hover {
        border-color: #66b1ff;
        background: #ecf5ff;
      }
    }

    .upload-content {
      .upload-icon {
        font-size: 48px;
        color: #409eff;
        margin-bottom: 16px;
      }

      .upload-text {
        font-size: 16px;
        color: #606266;
        margin-bottom: 8px;

        em {
          color: #409eff;
          font-style: normal;
        }
      }

      .upload-tip {
        font-size: 12px;
        color: #909399;
      }
    }
  }

  .file-info {
    margin-bottom: 16px;

    .file-size {
      color: #67c23a;
      font-size: 12px;
    }
  }

  .image-preview {
    margin-top: 16px;
    border: 1px solid #ebeef5;
    border-radius: 8px;
    overflow: hidden;

    .preview-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 8px 12px;
      background: #f5f7fa;
      border-bottom: 1px solid #ebeef5;
      font-size: 14px;
      font-weight: 500;
    }

    .preview-content {
      padding: 16px;
      text-align: center;
      background: #fff;

      .preview-image {
        max-width: 100%;
        max-height: 300px;
        border-radius: 4px;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
      }

      .pdf-preview {
        display: flex;
        flex-direction: column;
        align-items: center;
        padding: 20px;

        .el-icon {
          font-size: 48px;
          color: #909399;
          margin-bottom: 12px;
        }

        p {
          margin: 4px 0;
          color: #606266;
        }

        .pdf-filename {
          color: #409eff;
          font-weight: 500;
        }
      }
    }
  }

  .extract-button {
    width: 100%;
    margin-bottom: 16px;
  }

  .extract-button-group {
    display: flex;
    gap: 8px;
    margin-bottom: 16px;
  }

  .extract-button,
  .stop-button {
    flex: 1;
  }

  .stop-button {
    max-width: 120px;
  }
}

.status-card {
  :deep(.el-descriptions) {
    .el-descriptions__label {
      font-weight: 500;
    }
  }
}

.result-card {
  .result-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .result-overview {
    margin-bottom: 24px;
    padding: 16px;
    background: #f8fafc;
    border-radius: 8px;

    .overview-item {
      text-align: center;

      .overview-label {
        font-size: 12px;
        color: #909399;
        margin-bottom: 8px;
      }
    }
  }

  .content-tabs {
    margin-top: 16px;
  }
}

.empty-card {
  min-height: 400px;
  display: flex;
  align-items: center;
  justify-content: center;

  .empty-icon {
    font-size: 64px;
    color: #c0c4cc;
  }
}

:deep(.el-card) {
  border-radius: 12px;
  border: none;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);

  .el-card__header {
    border-bottom: 1px solid #ebeef5;
    padding: 16px 20px;
  }

  .el-card__body {
    padding: 20px;
  }
}

:deep(.el-alert) {
  border-radius: 8px;
}

:deep(.el-button) {
  border-radius: 8px;
}

:deep(.el-tabs--border-card) {
  border-radius: 8px;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}
</style>
