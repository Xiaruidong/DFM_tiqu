<template>
  <div class="image-extractor">
    <el-card header="图片信息提取">
      <!-- 上传区域 -->
      <el-upload
        class="upload-area"
        drag
        :auto-upload="false"
        :on-change="handleFileChange"
        accept="image/*,.pdf"
        :show-file-list="false"
      >
        <el-icon class="el-icon--upload"><upload-filled /></el-icon>
        <div class="el-upload__text">
          拖拽图片或PDF到此处或 <em>点击上传</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">
            支持 jpg/png/pdf 格式的工程图纸
          </div>
        </template>
      </el-upload>

      <!-- 提取按钮 -->
      <el-button
        type="primary"
        :loading="extracting"
        :disabled="!selectedFile"
        @click="extractInfo"
        class="extract-btn"
      >
        {{ extracting ? '提取中...' : '提取信息' }}
      </el-button>

      <!-- 结果展示 -->
      <div v-if="extractedData" class="result-section">
        <el-divider content-position="left">提取结果</el-divider>

        <!-- 概览信息 -->
        <el-descriptions :column="2" border>
          <el-descriptions-item label="文档类型">
            <el-tag>{{ extractedData.metadata?.document_type || '工程图纸' }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="置信度">
            <el-tag :type="getConfidenceType(extractedData.metadata?.confidence_score)">
              {{ (extractedData.metadata?.confidence_score * 100).toFixed(1) }}%
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item v-if="extractedData.metadata?.total_pages" label="PDF页数">
            {{ extractedData.metadata?.total_pages }}页
          </el-descriptions-item>
          <el-descriptions-item v-if="extractedData.metadata?.processed_pages" label="已处理">
            {{ extractedData.metadata?.processed_pages }}页
          </el-descriptions-item>
        </el-descriptions>

        <!-- PDF多页标签页 -->
        <el-tabs v-if="extractedData.metadata?.pages" type="border-card" class="page-tabs">
          <el-tab-pane
            v-for="(page, index) in extractedData.metadata.pages"
            :key="index"
            :label="`第${page.metadata.page_number}页`"
          >
            <div class="page-content">
              <!-- 每页的内容 -->
              <div v-if="page.dimensions" class="section">
                <h3>尺寸信息</h3>
                <el-table :data="page.dimensions?.rows" border stripe>
                  <el-table-column prop="序号" label="序号" width="60" />
                  <el-table-column label="尺寸标准" width="120">
                    <template #default="scope">
                      {{ scope.row.尺寸标准?.value }}{{ scope.row.尺寸标准?.unit }}
                      <el-tag v-if="scope.row.is_critical" size="small" type="warning">
                        ☆重点
                      </el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column prop="上公差" label="上公差" width="80" />
                  <el-table-column prop="下公差" label="下公差" width="80" />
                  <el-table-column label="标注原文" min-width="140">
                    <template #default="scope">
                      <span style="font-family: monospace">{{ scope.row.标注原文 || '-' }}</span>
                    </template>
                  </el-table-column>
                </el-table>
              </div>

              <div v-if="page.material_coating" class="section">
                <h3>材料与镀层</h3>
                <el-descriptions :column="1" border>
                  <el-descriptions-item label="镀层">
                    {{ page.material_coating?.镀层?.type }}
                    ({{ page.material_coating?.镀层?.thickness?.min }}-{{ page.material_coating?.镀层?.thickness?.max }} μm)
                  </el-descriptions-item>
                  <el-descriptions-item label="材料牌号">
                    {{ page.material_coating?.材料?.grade }}
                  </el-descriptions-item>
                </el-descriptions>
              </div>

              <div v-if="page.technical_requirements" class="section">
                <h3>技术要求</h3>
                <el-table :data="page.technical_requirements" border>
                  <el-table-column prop="序号" label="序号" width="60" />
                  <el-table-column prop="类别" label="类别" width="120" />
                  <el-table-column prop="内容" label="内容" />
                </el-table>
              </div>
            </div>
          </el-tab-pane>
        </el-tabs>

        <!-- 单页内容（非PDF） -->
        <template v-else>
          <!-- 尺寸信息表格 -->
          <div class="section">
            <h3>尺寸信息</h3>
            <el-table :data="extractedData.dimensions?.rows" border stripe>
              <el-table-column prop="序号" label="序号" width="60" />
              <el-table-column label="尺寸标准" width="120">
                <template #default="scope">
                  {{ scope.row.尺寸标准?.value }}{{ scope.row.尺寸标准?.unit }}
                  <el-tag v-if="scope.row.is_critical" size="small" type="warning">
                    ☆重点
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="上公差" label="上公差" width="80" />
              <el-table-column prop="下公差" label="下公差" width="80" />
            </el-table>
          </div>

          <!-- 材料信息 -->
          <div class="section">
            <h3>材料与镀层</h3>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="镀层">
                {{ extractedData.material_coating?.镀层?.type }}
                ({{ extractedData.material_coating?.镀层?.thickness?.min }}-{{ extractedData.material_coating?.镀层?.thickness?.max }} μm)
              </el-descriptions-item>
              <el-descriptions-item label="材料牌号">
                {{ extractedData.material_coating?.材料?.grade }}
              </el-descriptions-item>
              <el-descriptions-item label="剩磁(Br)">
                {{ extractedData.material_coating?.材料?.Br?.min }}-{{ extractedData.material_coating?.材料?.Br?.max }} kGs
              </el-descriptions-item>
            </el-descriptions>
          </div>

          <!-- 技术要求 -->
          <div class="section">
            <h3>技术要求</h3>
            <el-table :data="extractedData.technical_requirements" border>
              <el-table-column prop="序号" label="序号" width="60" />
              <el-table-column prop="类别" label="类别" width="120" />
              <el-table-column prop="内容" label="内容" />
            </el-table>
          </div>
        </template>

        <!-- JSON导出 -->
        <div class="export-section">
          <el-button @click="exportJSON" type="success" :icon="Download">
            导出JSON
          </el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled, Download } from '@element-plus/icons-vue'
import type { UploadFile } from 'element-plus'
import axios from 'axios'

interface ExtractedData {
  metadata: {
    document_type: string
    extraction_timestamp: string
    confidence_score: number
  }
  dimensions: {
    rows: Array<{
      序号: number
      尺寸标准: {
        value: number
        unit: string
        type: string
      }
      上公差: number
      下公差: number
      is_critical: boolean
    }>
  }
  material_coating: {
    镀层: {
      type: string
      thickness: { min: number; max: number; unit: string }
    }
    材料: {
      grade: string
      Br: { min: number; max: number; unit: string }
    }
  }
  technical_requirements: Array<{
    序号: number
    类别: string
    内容: string
  }>
}

const selectedFile = ref<File | null>(null)
const extracting = ref(false)
const extractedData = ref<ExtractedData | null>(null)

const handleFileChange = (file: UploadFile) => {
  if (file.raw) {
    selectedFile.value = file.raw
    ElMessage.success(`已选择文件：${file.name}`)
  }
}

const extractInfo = async () => {
  if (!selectedFile.value) {
    ElMessage.warning('请先上传图片')
    return
  }

  extracting.value = true

  try {
    const formData = new FormData()
    formData.append('file', selectedFile.value)

    // 添加进度提示
    ElMessage.info('正在处理文件，请稍候...')

    const response = await axios.post('/api/extract', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000  // PDF处理可能需要更长时间
    })

    extractedData.value = response.data

    // 根据文件类型显示不同消息
    const fileName = selectedFile.value?.name || ''
    if (fileName.toLowerCase().endsWith('.pdf')) {
      const pageCount = response.data.extracted_data?.metadata?.total_pages || 0
      ElMessage.success(`PDF处理完成！共${pageCount}页`)
    } else {
      ElMessage.success('信息提取成功！')
    }
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '提取失败')
  } finally {
    extracting.value = false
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
  link.download = 'extracted-data.json'
  link.click()
  URL.revokeObjectURL(url)

  ElMessage.success('JSON导出成功！')
}
</script>

<style scoped>
.image-extractor {
  max-width: 1200px;
  margin: 20px auto;
  padding: 20px;
}

.upload-area {
  margin: 20px 0;
}

.extract-btn {
  width: 100%;
  margin-bottom: 20px;
}

.result-section {
  margin-top: 30px;
}

.section {
  margin: 20px 0;
}

.section h3 {
  margin-bottom: 10px;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 16px;
  font-weight: 700;
  line-height: 24px;
  color: #1d304d;
}

.page-tabs {
  margin: 20px 0;
}

.page-content {
  padding: 10px;
}

.export-section {
  margin-top: 20px;
  text-align: center;
}
</style>
