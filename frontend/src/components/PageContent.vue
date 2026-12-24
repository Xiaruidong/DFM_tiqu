<template>
  <div class="page-content">
    <!-- 尺寸信息 -->
    <div v-if="content.dimensions" class="content-section">
      <h3 class="section-title">
        <el-icon><Histogram /></el-icon>
        尺寸信息
      </h3>
      <el-table
        :data="content.dimensions.rows"
        border
        stripe
        class="data-table"
        :empty-text="'暂无尺寸数据'"
      >
        <el-table-column prop="序号" label="序号" width="72" align="center" />
        <el-table-column label="尺寸标准" min-width="180" align="center">
          <template #default="scope">
            <div class="dimension-cell">
              <span class="dimension-symbol">{{ scope.row.尺寸标准?.symbol || '' }}</span>
              <span class="dimension-value">{{ scope.row.尺寸标准?.value }}</span>
              <span class="dimension-unit">{{ scope.row.尺寸标准?.unit }}</span>
              <el-tag
                v-if="scope.row.is_critical"
                size="small"
                type="warning"
                class="critical-tag"
              >
                ☆重点
              </el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="上公差" label="上公差" width="100" align="center">
          <template #default="scope">
            <span :class="getToleranceClass(scope.row.上公差)">
              {{ formatTolerance(scope.row.上公差) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="下公差" label="下公差" width="100" align="center">
          <template #default="scope">
            <span :class="getToleranceClass(scope.row.下公差)">
              {{ formatTolerance(scope.row.下公差) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="100" align="center">
          <template #default="scope">
            <el-tag size="small" :type="getDimensionTypeTag(scope.row.尺寸标准?.type)">
              {{ getDimensionTypeName(scope.row.尺寸标准?.type) }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 材料与镀层 -->
    <div v-if="content.material_coating" class="content-section">
      <h3 class="section-title">
        <el-icon><Edit /></el-icon>
        材料与镀层
        <el-tag v-if="content.material_coating.raw_markdown" size="small" type="info" style="margin-left: 8px">
          AI原始提取结果
        </el-tag>
      </h3>

      <!-- 优先展示AI原始markdown表格 -->
      <div v-if="materialMarkdownTable" class="raw-markdown-table">
        <table class="md-table">
          <thead>
            <tr>
              <th v-for="(header, idx) in materialMarkdownTable.headers" :key="idx">
                {{ header }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, rowIdx) in materialMarkdownTable.rows" :key="rowIdx">
              <td v-for="(cell, cellIdx) in row" :key="cellIdx">{{ cell }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 无原始表格时回退到结构化展示 -->
      <el-descriptions v-else :column="2" border class="material-descriptions">
        <el-descriptions-item label="镀层类型">
          <el-tag type="primary">{{ content.material_coating.镀层?.type }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="镀层厚度">
          {{ content.material_coating.镀层?.thickness?.min }}-{{ content.material_coating.镀层?.thickness?.max }}
          {{ content.material_coating.镀层?.thickness?.unit }}
        </el-descriptions-item>
        <el-descriptions-item label="材料牌号">
          <el-tag type="success">{{ content.material_coating.材料?.grade }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="剩磁 (Br)">
          <span v-if="content.material_coating.材料?.Br">
            {{ typeof content.material_coating.材料.Br === 'object' && content.material_coating.材料.Br.min !== undefined
              ? `${content.material_coating.材料.Br.min}-${content.material_coating.材料.Br.max} ${content.material_coating.材料.Br.unit}`
              : content.material_coating.材料.Br }}
          </span>
          <span v-else class="text-muted">-</span>
        </el-descriptions-item>
        <el-descriptions-item label="矫顽力 (Hcj)">
          <span v-if="content.material_coating.材料?.Hcj">
            {{ typeof content.material_coating.材料.Hcj === 'object' && content.material_coating.材料.Hcj.value !== undefined
              ? `${content.material_coating.材料.Hcj.operator || ''}${content.material_coating.材料.Hcj.value} ${content.material_coating.材料.Hcj.unit || ''}`
              : content.material_coating.材料.Hcj }}
          </span>
          <span v-else class="text-muted">-</span>
        </el-descriptions-item>
      </el-descriptions>
    </div>

    <!-- 技术要求 -->
    <div v-if="content.technical_requirements" class="content-section">
      <h3 class="section-title">
        <el-icon><Finished /></el-icon>
        技术要求
      </h3>
      <el-table
        :data="content.technical_requirements"
        border
        stripe
        class="data-table requirements-table"
        :empty-text="'暂无技术要求'"
      >
        <el-table-column prop="序号" label="序号" width="72" align="center" />
        <el-table-column prop="类别" label="类别" width="120" align="center">
          <template #default="scope">
            <el-tag size="small" :type="getCategoryType(scope.row.类别)">
              {{ scope.row.类别 }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="内容" label="内容" min-width="200">
          <template #default="scope">
            <div class="requirement-content">
              {{ scope.row.内容 }}
              <div v-if="scope.row.条件 || scope.row.标准" class="requirement-detail">
                <el-tag
                  v-if="scope.row.条件"
                  size="small"
                  type="info"
                  class="condition-tag"
                >
                  条件: {{ formatCondition(scope.row.条件) }}
                </el-tag>
                <el-tag
                  v-if="scope.row.标准"
                  size="small"
                  type="warning"
                  class="standard-tag"
                >
                  标准: {{ formatStandard(scope.row.标准) }}
                </el-tag>
              </div>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 图纸信息 -->
    <div v-if="content.drawing_info" class="content-section">
      <h3 class="section-title">
        <el-icon><Calendar /></el-icon>
        图纸信息
      </h3>
      <el-descriptions :column="2" border class="drawing-descriptions">
        <el-descriptions-item
          v-for="(value, key) in content.drawing_info"
          :key="key"
          :label="key"
        >
          {{ value || '-' }}
        </el-descriptions-item>
      </el-descriptions>
    </div>

    <!-- 页面元数据 -->
    <div v-if="content.metadata" class="content-section metadata-section">
      <el-collapse>
        <el-collapse-item title="页面元数据" name="metadata">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item
              v-for="(value, key) in content.metadata"
              :key="key"
              :label="key"
            >
              {{ formatMetadataValue(value) }}
            </el-descriptions-item>
          </el-descriptions>
        </el-collapse-item>
      </el-collapse>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Edit, Calendar, Histogram, Finished } from '@element-plus/icons-vue'
import type { PageData } from '@/types/extraction'

interface Props {
  content: PageData
}

const props = defineProps<Props>()

// 解析AI原始markdown表格（材料与镀层）
const materialMarkdownTable = computed(() => {
  const raw = props.content?.material_coating?.raw_markdown
  if (!raw || typeof raw !== 'string') return null

  const lines = raw.split('\n').map((line: string) => line.trim())
  const tableLines = lines.filter((line: string) => line.startsWith('|') && line.endsWith('|'))
  if (tableLines.length < 2) return null

  const parseRow = (line: string): string[] =>
    line.split('|').slice(1, -1).map((cell: string) => cell.trim())

  // 第一行为表头
  const headers = parseRow(tableLines[0])
  if (headers.length === 0) return null

  const rows: string[][] = []
  for (const line of tableLines.slice(1)) {
    // 跳过分隔线 |---|---|
    if (/^\|[\s\-|:]+\|$/.test(line)) continue
    const cells = parseRow(line)
    if (cells.length > 0) rows.push(cells)
  }

  if (rows.length === 0) return null
  return { headers, rows }
})

// 格式化公差显示
const formatTolerance = (value: number | null | undefined): string => {
  if (value === null || value === undefined || value === '') return '—'  // 粗糙度/VD行无公差
  if (value === 0) return '0'
  if (value > 0) return `+${value}`
  return String(value)
}

// 公差样式
const getToleranceClass = (value: number | null | undefined): string => {
  if (value === null || value === undefined || value === '') return 'tolerance-zero'
  if (value === 0) return 'tolerance-zero'
  if (value > 0) return 'tolerance-positive'
  return 'tolerance-negative'
}

// 尺寸类型标签样式
const getDimensionTypeTag = (type?: string): string => {
  const typeMap: Record<string, string> = {
    linear: 'primary',
    angular: 'success',
    diameter: 'warning',
    other: 'info'
  }
  return typeMap[type || 'other'] || 'info'
}

// 尺寸类型名称
const getDimensionTypeName = (type?: string): string => {
  const typeMap: Record<string, string> = {
    linear: '线性',
    angular: '角度',
    diameter: '直径',
    other: '其他'
  }
  return typeMap[type || 'other'] || '其他'
}

// 技术要求类别标签样式
const getCategoryType = (category: string): string => {
  const categoryMap: Record<string, string> = {
    '外观检查': 'success',
    '性能测试': 'warning',
    '耐腐蚀测试': 'danger',
    '尺寸标注': 'primary',
    '标注说明': 'info'
  }
  return categoryMap[category] || 'info'
}

// 格式化测试条件
const formatCondition = (condition: any): string => {
  const parts: string[] = []
  if (condition.温度) parts.push(`${condition.温度}${condition.温度单位 || '℃'}`)
  if (condition.时间) parts.push(`${condition.时间}${condition.时间单位 || 'h'}`)
  return parts.join('，') || '-'
}

// 格式化测试标准
const formatStandard = (standard: any): string => {
  if (!standard) return '-'
  const parts: string[] = []
  if (standard.类型) parts.push(standard.类型)
  if (standard.阈值 !== undefined) parts.push(`${standard.阈值}${standard.单位 || ''}`)
  if (standard.比较) parts.push(standard.比较)
  return parts.join(' ') || '-'
}

// 格式化元数据值
const formatMetadataValue = (value: any): string => {
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value ?? '-')
}
</script>

<style scoped>
.page-content {
  padding: 16px;
}

.content-section {
  margin-bottom: 24px;

  &:last-child {
    margin-bottom: 0;
  }
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 18px;
  font-weight: 700;
  line-height: 26px;
  color: #1d304d;
  margin: 0 0 12px 0;
  padding-bottom: 8px;
  border-bottom: 1px solid #d5dfeb;
}

.data-table {
  :deep(.el-table__header) {
    th {
      background-color: #eaf0f6;
      font-weight: 700;
      color: #1d304d;
    }
  }

  :deep(.el-table__body) {
    .dimension-cell {
      display: flex;
      align-items: center;
      gap: 4px;
      justify-content: center;
      flex-wrap: nowrap;
      white-space: nowrap;

      .dimension-symbol {
        font-size: 13px;
        color: #104ca6;
      }

      .dimension-value {
        font-family: Inter, "Segoe UI", "Noto Sans SC", sans-serif;
        font-weight: 600;
        color: #1d304d;
      }

      .dimension-unit {
        font-size: 13px;
        line-height: 20px;
        color: #60718a;
      }

      .critical-tag {
        margin-left: 4px;
      }
    }
  }
}

.requirements-table {
  .requirement-content {
    .requirement-detail {
      display: flex;
      gap: 8px;
      margin-top: 4px;

      .condition-tag,
      .standard-tag {
        font-size: 12px;
        line-height: 18px;
      }
    }
  }
}

.tolerance-positive {
  color: #18745d;
  font-weight: 500;
}

.tolerance-negative {
  color: #b83f4f;
  font-weight: 500;
}

.tolerance-zero {
  color: #60718a;
}

.material-descriptions,
.drawing-descriptions {
  :deep(.el-descriptions__label) {
    font-weight: 500;
  }
}

.metadata-section {
  :deep(.el-collapse-item__header) {
    font-size: 14px;
    font-weight: 700;
    line-height: 22px;
    color: #1d304d;
  }
}

.text-muted {
  color: #60718a;
}

.raw-markdown-table {
  overflow-x: auto;
  border-radius: 8px;
  border: 1px solid #d5dfeb;

  .md-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 14px;
    line-height: 22px;

    th {
      background-color: #eaf0f6;
      font-weight: 700;
      color: #1d304d;
      padding: 8px;
      text-align: left;
      border-bottom: 1px solid #eaf0f6;
      white-space: nowrap;
    }

    td {
      padding: 8px;
      color: #3b506e;
      border-bottom: 1px solid #eaf0f6;
    }

    tbody tr:nth-child(even) {
      background-color: #f5f7fa;
    }

    tbody tr:hover {
      background-color: #eaf0f6;
    }
  }
}

:deep(.el-table) {
  border-radius: 8px;
  overflow: hidden;
}

:deep(.el-descriptions) {
  border-radius: 8px;
  overflow: hidden;
}

:deep(.el-tag) {
  border-radius: 4px;
}
</style>