<template>
  <div class="history-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <h1 class="page-title">
        <el-icon class="title-icon"><Clock /></el-icon>
        历史提取任务
      </h1>
      <p class="page-subtitle">查看和管理历史提取的图纸数据</p>
    </div>

    <div class="main-content">
      <el-card shadow="hover">
        <template #header>
          <div class="card-header">
            <div class="header-left">
              <el-icon><List /></el-icon>
              <span>任务列表</span>
              <el-tag size="small" type="info">{{ historyList.length }} 条记录</el-tag>
            </div>
            <el-button size="small" @click="loadHistory" :loading="loading">
              <el-icon><Refresh /></el-icon>
              刷新
            </el-button>
          </div>
        </template>

        <el-table
          :data="historyList"
          v-loading="loading"
          border
          stripe
          :empty-text="'暂无历史任务，请先在提取页面完成提取'"
        >
          <el-table-column prop="filename" label="文件名" min-width="200">
            <template #default="scope">
              <el-icon style="vertical-align: middle; margin-right: 6px"><Document /></el-icon>
              {{ scope.row.filename }}
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="提取时间" width="170" align="center" />
          <el-table-column label="提取策略" width="140" align="center">
            <template #default="scope">
              <el-tag size="small" :type="strategyTagType(scope.row.strategy)">
                {{ strategyName(scope.row.strategy) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="尺寸数据" width="100" align="center">
            <template #default="scope">
              <el-tag size="small" type="success">{{ scope.row.summary?.dimension_count ?? 0 }} 行</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="技术要求" width="100" align="center">
            <template #default="scope">
              <el-tag size="small" type="warning">{{ scope.row.summary?.requirement_count ?? 0 }} 条</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" align="center" fixed="right">
            <template #default="scope">
              <el-button size="small" type="primary" @click="viewDetail(scope.row)">
                <el-icon><View /></el-icon>
                查看
              </el-button>
              <el-button size="small" type="danger" @click="handleDelete(scope.row)">
                <el-icon><Delete /></el-icon>
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>

    <!-- 详情抽屉 -->
    <el-drawer
      v-model="detailVisible"
      :title="detailTitle"
      size="60%"
      :destroy-on-close="true"
    >
      <div v-if="detailLoading" class="detail-loading">
        <el-skeleton :rows="8" animated />
      </div>
      <div v-else-if="detailRecord" class="detail-content">
        <!-- 记录信息 -->
        <el-descriptions :column="3" border size="small" class="record-info">
          <el-descriptions-item label="文件名">{{ detailRecord.filename }}</el-descriptions-item>
          <el-descriptions-item label="提取时间">{{ detailRecord.created_at }}</el-descriptions-item>
          <el-descriptions-item label="策略">{{ strategyName(detailRecord.strategy) }}</el-descriptions-item>
        </el-descriptions>

        <!-- 提取结果（复用PageContent组件） -->
        <PageContent
          v-if="detailContent"
          :content="detailContent"
        />
        <el-empty v-else description="无提取数据" />
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Clock, List, Refresh, Document, View, Delete
} from '@element-plus/icons-vue'
import { extractionApi } from '@/api/extraction'
import type { HistoryListItem, HistoryRecord } from '@/api/extraction'
import PageContent from '@/components/PageContent.vue'

const historyList = ref<HistoryListItem[]>([])
const loading = ref(false)

// 详情抽屉
const detailVisible = ref(false)
const detailLoading = ref(false)
const detailRecord = ref<HistoryRecord | null>(null)

const detailTitle = computed(() =>
  detailRecord.value ? `提取详情 - ${detailRecord.value.filename}` : '提取详情'
)

// 详情内容：兼容 {extracted_data: {...}} 或直接数据结构
const detailContent = computed(() => {
  if (!detailRecord.value) return null
  const data = detailRecord.value.extracted_data
  return data?.extracted_data || data || null
})

onMounted(() => {
  loadHistory()
})

const loadHistory = async () => {
  loading.value = true
  try {
    historyList.value = await extractionApi.getHistoryList()
  } catch (error: any) {
    ElMessage.error(`获取历史任务失败: ${error.message || error}`)
  } finally {
    loading.value = false
  }
}

const viewDetail = async (item: HistoryListItem) => {
  detailVisible.value = true
  detailLoading.value = true
  detailRecord.value = null
  try {
    detailRecord.value = await extractionApi.getHistoryDetail(item.id)
  } catch (error: any) {
    ElMessage.error(`获取详情失败: ${error.message || error}`)
    detailVisible.value = false
  } finally {
    detailLoading.value = false
  }
}

const handleDelete = async (item: HistoryListItem) => {
  try {
    await ElMessageBox.confirm(
      `确定删除 "${item.filename}" 的提取记录吗？`,
      '删除确认',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
    await extractionApi.deleteHistory(item.id)
    ElMessage.success('删除成功')
    await loadHistory()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(`删除失败: ${error.message || error}`)
    }
  }
}

const strategyName = (strategy: string): string => {
  const map: Record<string, string> = {
    llm_only: 'AI智能提取',
    ocr_priority: 'OCR优先',
    llm_priority: 'AI优先',
    ocr_only: '纯OCR'
  }
  return map[strategy] || strategy || '未知'
}

const strategyTagType = (strategy: string): string => {
  const map: Record<string, string> = {
    llm_only: 'primary',
    ocr_priority: 'success',
    llm_priority: 'warning',
    ocr_only: 'info'
  }
  return map[strategy] || 'info'
}
</script>

<style scoped>
.history-page {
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
  justify-content: space-between;

  .header-left {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 500;
  }
}

.detail-content {
  .record-info {
    margin-bottom: 16px;
  }
}

.detail-loading {
  padding: 20px;
}
</style>
