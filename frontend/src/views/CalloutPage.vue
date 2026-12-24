<template>
  <div class="callout-page">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span>1. 符号级高精度尺寸提取（两阶段 + 人工校验）</span>
          <el-tag size="small" type="info">检测圈号 → 人工校验 → 尺寸精读</el-tag>
        </div>
      </template>

      <el-upload drag :auto-upload="true" :show-file-list="false" :http-request="handleUpload"
        accept="image/*,application/pdf" :disabled="loading">
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">拖拽图纸到此处，或<em>点击上传</em>（PDF / 图片）</div>
      </el-upload>

      <el-alert v-if="loading" :closable="false" type="info" class="status-bar" :title="statusText" show-icon />
      <el-alert v-else-if="error" :closable="false" type="error" class="status-bar" :title="error" show-icon />
    </el-card>

    <!-- 阶段1结果：人工校验 -->
    <el-card v-if="phase === 'review'" shadow="never" class="result-card">
      <template #header>
        <div class="card-header">
          <span>
            第一步·人工校验
            <el-tag size="small" :type="drawMode === 'direct' ? 'warning' : 'success'">
              {{ drawMode === 'direct' ? '直接标注式' : '带圈序号式' }}
            </el-tag>
            <el-tag size="small">{{ symbols.length }} 个候选</el-tag>
            <el-tag size="small" type="success" class="gap">已识别圈号 {{ digitCount }} 个</el-tag>
          </span>
          <span>
            <el-button size="small" :type="addMode ? 'warning' : 'default'" @click="toggleAddMode">
              {{ addMode ? '退出补漏模式' : '补漏：点击标注图添加' }}
            </el-button>
            <el-button size="small" type="primary" @click="submitPhase2">
              确认并开始尺寸识别（{{ keptCount }} 个符号）→
            </el-button>
          </span>
        </div>
      </template>

      <div class="annotated">
        <div class="annotated-label">
          标注图（灰色 = 检测到的符号）{{ addMode ? ' —— 补漏模式：在图上点击遗漏符号的位置' : '（点击可放大）' }}：
        </div>
        <div v-for="(img, pi) in annotatedImages" :key="pi" class="ann-wrap">
          <div class="ann-box" :class="{ drawing: addMode }"
            @mousedown="onDown($event, pi)" @mousemove="onMove($event)" @mouseup="onUp($event)">
            <el-image :src="assetUrl(img)" :preview-src-list="addMode ? [] : annotatedImages.map(assetUrl)"
              preview-teleported fit="contain" class="annotated-img" />
            <div v-if="dragRect" class="drag-rect"
              :style="{ left: dragRect.l + 'px', top: dragRect.t + 'px', width: dragRect.w + 'px', height: dragRect.h + 'px' }"></div>
          </div>
          <div v-if="addMode" class="ann-hint">单击加点，或按住拖动画框圈住漏掉的符号（第{{ pi + 1 }}页）</div>
        </div>
      </div>

      <div class="annotated-label">候选符号（删除误检 / 修正圈号；无圈号的可留空自动再识）：</div>
      <div class="crop-wall">
        <div v-for="s in symbols" :key="s.idx" class="crop-item" :class="{ pending: !s.digit_guess, removed: s._removed }">
          <el-image :src="assetUrl(s.symbol_crop)" preview-teleported :preview-src-list="[assetUrl(s.symbol_crop)]" fit="contain" />
          <div class="crop-tag">
            <el-input v-if="drawMode === 'callout'" v-model="s.digit_guess" size="small" placeholder="无" style="width: 64px" @change="s._edited = true" />
            <span v-else class="raw" style="font-size:12px">{{ s.raw_guess || '?' }}</span>
          </div>
          <div class="crop-sub">{{ drawMode === 'callout' && s.digit_uncertain ? '识别不稳' : (drawMode === 'direct' ? (s.type_guess || '') : '') }}</div>
          <el-button size="small" link :type="s._removed ? 'success' : 'danger'"
            @click="s._removed = !s._removed">{{ s._removed ? '恢复' : '删除' }}</el-button>
        </div>
      </div>

      <div v-if="addedPoints.length" class="annotated-label">
        补漏点位（{{ addedPoints.length }} 个，可填序号，留空自动识别）：
      </div>
      <div class="crop-wall">
        <div v-for="(p, i) in addedPoints" :key="'ap' + i" class="crop-item">
          <div class="crop-point">P{{ i + 1 }} {{ p.w ? '框选' : '点选' }}<br />页{{ p.page + 1 }}<br />({{ Math.round(p.x) }},{{ Math.round(p.y) }}{{ p.w ? ' ' + Math.round(p.w) + '×' + Math.round(p.h) : '' }})</div>
          <div class="crop-tag"><el-input v-model="p.digit" size="small" placeholder="序号" style="width: 64px" /></div>
          <el-button size="small" link type="danger" @click="addedPoints.splice(i, 1)">移除</el-button>
        </div>
      </div>
    </el-card>

    <!-- 阶段2结果：逐行确认 -->
    <el-card v-if="rows.length" shadow="never" class="result-card">
      <template #header>
        <div class="card-header">
          <span>
            第二步·提取结果
            <el-tag size="small">{{ rows.length }} 行</el-tag>
            <el-tag v-if="lowCount" size="small" type="warning" class="gap">{{ lowCount }} 行待核对</el-tag>
          </span>
          <span>
            <el-button size="small" @click="exportJson">导出JSON</el-button>
            <el-button size="small" type="success" @click="saveForExtraction">保存核对结果</el-button>
            <el-button size="small" type="primary" @click="confirmAll">确认全部</el-button>
          </span>
        </div>
      </template>

      <el-table :data="rows" border size="small" :row-class-name="rowClass">
        <el-table-column label="序号" width="72" prop="序号" />
        <el-table-column label="符号" width="90">
          <template #default="{ row }">
            <el-image :src="assetUrl(row.symbol_crop)" preview-teleported :preview-src-list="[assetUrl(row.symbol_crop)]" fit="contain" style="height:52px" />
          </template>
        </el-table-column>
        <el-table-column label="标注区域" width="150">
          <template #default="{ row }">
            <el-image :src="assetUrl(row.dim_crop)" preview-teleported :preview-src-list="[assetUrl(row.dim_crop)]" fit="contain" style="height:52px" />
          </template>
        </el-table-column>
        <el-table-column label="标注原文" min-width="170">
          <template #default="{ row }"><span class="raw">{{ row.标注原文 }}</span></template>
        </el-table-column>
        <el-table-column label="描述" min-width="170">
          <template #default="{ row }">
            <el-input v-model="row.描述" size="small" placeholder="—" @change="row._edited = true" />
          </template>
        </el-table-column>
        <el-table-column label="数值" width="120">
          <template #default="{ row }">
            <el-input v-model="row.尺寸标准.value" size="small" @change="row._edited = true" />
          </template>
        </el-table-column>
        <el-table-column label="上公差" width="100">
          <template #default="{ row }"><el-input v-model="row.上公差" size="small" @change="row._edited = true" /></template>
        </el-table-column>
        <el-table-column label="下公差" width="100">
          <template #default="{ row }"><el-input v-model="row.下公差" size="small" @change="row._edited = true" /></template>
        </el-table-column>
        <el-table-column label="关键" width="72">
          <template #default="{ row }"><el-checkbox v-model="row.is_critical" @change="row._edited = true" /></template>
        </el-table-column>
        <el-table-column label="置信" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.low_confidence" type="warning" size="small">待核对</el-tag>
            <el-tag v-else type="success" size="small">一致</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="200">
          <template #default="{ row, $index }">
            <div class="table-actions">
              <el-tag v-if="row._confirmed" type="success" size="small">已确认</el-tag>
              <el-button v-else size="small" link type="primary" @click="row._confirmed = true">确认</el-button>
              <el-button size="small" link type="warning" @click="openReread(row)">调整裁剪</el-button>
              <el-button size="small" link type="danger" @click="rows.splice($index, 1)">删除</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <div class="hint">提示：黄色行为投票不一致的低置信结果，请对照"标注区域"小图核对数值（注意 0.830 / 0.827 这类末位数字差异）。</div>

      <div v-if="skippedRows.length" class="annotated-label" style="margin-top:14px">
        未成行的符号（{{ skippedRows.length }} 个，含原因）：
      </div>
      <el-table v-if="skippedRows.length" :data="skippedRows" border size="small">
        <el-table-column label="符号" width="90">
          <template #default="{ row }">
            <el-image v-if="row.symbol_crop" :src="assetUrl(row.symbol_crop)" preview-teleported
              :preview-src-list="[assetUrl(row.symbol_crop)]" fit="contain" style="height:48px" />
          </template>
        </el-table-column>
        <el-table-column label="区域" width="150">
          <template #default="{ row }">
            <el-image v-if="row.dim_crop" :src="assetUrl(row.dim_crop)" preview-teleported
              :preview-src-list="[assetUrl(row.dim_crop)]" fit="contain" style="height:48px" />
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column label="序号" prop="序号" width="70">
          <template #default="{ row }">{{ row.序号 ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="未成行原因" prop="reason" min-width="200" />
        <el-table-column label="操作" width="112">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button size="small" link type="warning" @click="openReread(row, true)">框选重读</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-alert v-if="nextStepReady" type="success" :closable="false" class="next-step" show-icon>
        <template #title>
          核对完成：结果已保存（{{ nextStepCount }} 行）。
          <el-button type="primary" size="small" class="next-btn" @click="goExtraction">
            进入完整信息提取（自动使用本文件） →
          </el-button>
        </template>
      </el-alert>
    </el-card>

    <!-- 调整裁剪重读弹窗 -->
    <el-dialog v-model="rereadVisible" title="调整裁剪框并重读" width="72%" top="4vh">
      <div v-if="rereadRow" class="reread-tip">
        目标行：序号 {{ rereadRow.序号 ?? '-' }} ｜ 当前标注：{{ rereadRow.标注原文 || rereadRow.reason || '-' }}<br />
        在下图上<b>拖拽画框</b>圈住该符号及其标注（框住完整标注文字），然后点"重读"。
      </div>
      <div class="ann-box drawing" @mousedown="onRrDown($event)" @mousemove="onRrMove($event)" @mouseup="onRrUp($event)">
        <el-image v-if="annotatedImages[rereadPage]" :src="assetUrl(annotatedImages[rereadPage])" fit="contain" class="reread-img" />
        <div v-if="rrRect" class="drag-rect"
          :style="{ left: rrRect.l + 'px', top: rrRect.t + 'px', width: rrRect.w + 'px', height: rrRect.h + 'px' }"></div>
      </div>
      <div v-if="rrBox" class="reread-tip" style="color:#18745d">
        已框选：{{ Math.round(rrBox.w) }}×{{ Math.round(rrBox.h) }} pt @ ({{ Math.round(rrBox.x) }}, {{ Math.round(rrBox.y) }})
        <span style="color:#60718a">（可重新拖框覆盖）</span>
      </div>
      <template #footer>
        <el-button @click="rereadVisible = false">取消</el-button>
        <el-button type="primary" :loading="rereading" :disabled="!rrBox" @click="doReread">重读该符号</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { assetUrl, saveCalloutConfirm } from '@/api/extraction'
import { setPipelineFile } from '@/store/pipeline'
import { useRouter } from 'vue-router'
const router = useRouter()

const loading = ref(false)
const statusText = ref('')
const error = ref('')
const phase = ref<'' | 'review' | 'done'>('')
const taskId = ref('')
const sourceFile = ref('')
const sourceFileObj = ref<File | null>(null)
const annotatedImages = ref<string[]>([])
const symbols = ref<any[]>([])
const addedPoints = ref<any[]>([])
const pageSizes = ref<number[][]>([])
const drawMode = ref<'callout' | 'direct'>('callout')
const addMode = ref(false)
const rows = ref<any[]>([])
const nextStepReady = ref(false)
const skippedRows = ref<any[]>([])
const nextStepCount = ref(0)

const digitCount = computed(() => symbols.value.filter(s => s.digit_guess && !s._removed).length)
const keptCount = computed(() => symbols.value.filter(s => !s._removed).length + addedPoints.value.length)
const lowCount = computed(() => rows.value.filter(r => r.low_confidence).length)

async function handleUpload(opt: any) {
  loading.value = true
  error.value = ''
  phase.value = ''
  symbols.value = []
  addedPoints.value = []
  rows.value = []
  nextStepReady.value = false
  sourceFileObj.value = opt.file as File
  statusText.value = '阶段1：检测符号并识别圈号（约30~90秒）...'
  try {
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
    const fd = new FormData()
    fd.append('file', opt.file)
    const resp = await fetch(`${baseUrl}/api/callouts/phase1`, { method: 'POST', body: fd })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(err.detail || '阶段1失败')
    }
    const d = await resp.json()
    taskId.value = d.task_id
    sourceFile.value = opt.file.name
    annotatedImages.value = d.annotated_images || []
    pageSizes.value = d.page_sizes || [[1191, 842]]
    // 默认：未识别出圈号的候选标记删除（用户可恢复）
    drawMode.value = d.mode || 'callout'
    symbols.value = (d.symbols || []).map((s: any) => ({
      ...s,
      // direct模式无圈号概念，默认全部保留；callout模式无圈号的默认删除
      _removed: drawMode.value === 'callout' && !s.digit_guess,
      _edited: false,
    }))
    phase.value = 'review'
    if (drawMode.value === 'direct') {
      ElMessage.success(`识别为直接标注式图纸：检测到 ${symbols.value.length} 个尺寸标注锚点。请校验后继续`)
    } else {
      ElMessage.success(`检测到 ${symbols.value.length} 个候选，其中 ${symbols.value.filter((s: any) => s.digit_guess).length} 个识别出圈号。请人工校验后继续`)
    }
  } catch (e: any) {
    error.value = e.message || '阶段1失败'
  } finally {
    loading.value = false
  }
}

function toggleAddMode() {
  addMode.value = !addMode.value
  if (addMode.value) ElMessage.info('补漏模式：在标注图上点击遗漏符号的位置（页面缩放比例不影响相对坐标）')
}

const dragRect = ref<{ l: number; t: number; w: number; h: number } | null>(null)
let dragStart: { x: number; y: number; page: number } | null = null

// 坐标基准用内层真实img元素（fit=contain会在容器内留白letterbox，
// 按容器算坐标会产生偏移，必须按img实际渲染区域算）
function imgElOf(box: HTMLElement): HTMLElement {
  return box.querySelector('img') || box
}
function relPos(evt: MouseEvent, el: HTMLElement) {
  const img = imgElOf(el)
  const r = img.getBoundingClientRect()
  return { rx: (evt.clientX - r.left) / r.width, ry: (evt.clientY - r.top) / r.height, r, img }
}

function onDown(evt: MouseEvent, pageIdx: number) {
  if (!addMode.value || evt.button !== 0) return
  const el = evt.currentTarget as HTMLElement
  const box = el.getBoundingClientRect()
  dragStart = { x: evt.clientX, y: evt.clientY, page: pageIdx }
  dragRect.value = { l: evt.clientX - box.left, t: evt.clientY - box.top, w: 0, h: 0 }
  evt.preventDefault()
}
function onMove(evt: MouseEvent) {
  if (!dragStart || !dragRect.value) return
  const el = evt.currentTarget as HTMLElement
  const r = el.getBoundingClientRect()
  const cur = { x: evt.clientX - r.left, y: evt.clientY - r.top }
  dragRect.value = {
    l: Math.min(cur.x, dragRect.value.l), t: Math.min(cur.y, dragRect.value.t),
    w: Math.abs(cur.x - (dragStart.x - r.left)), h: Math.abs(cur.y - (dragStart.y - r.top)),
  }
}
function onUp(evt: MouseEvent) {
  if (!dragStart) return
  const el = evt.currentTarget as HTMLElement
  const dist = Math.hypot(evt.clientX - dragStart.x, evt.clientY - dragStart.y)
  const pageIdx = dragStart.page
  dragStart = null
  const rect = dragRect.value
  dragRect.value = null
  const sz = pageSizes.value[pageIdx] || [1191, 842]
  if (dist < 8) {
    // 单击：坐标按内层img区域换算（消除letterbox偏移）
    const { rx, ry } = relPos(evt, el)
    if (rx < 0 || rx > 1 || ry < 0 || ry > 1) return
    addedPoints.value.push({ page: pageIdx, x: rx * sz[0], y: ry * sz[1], digit: '' })
    ElMessage.success(`已添加点位（第${pageIdx + 1}页）`)
  } else if (rect && rect.w > 10 && rect.h > 10) {
    // 拖拽框选：把视觉框(相对容器)换算到内层img坐标系再转页面pt
    const img = imgElOf(el)
    const ir = img.getBoundingClientRect()
    const br = el.getBoundingClientRect()
    // 视觉框在容器内的位置 → 容器相对img的偏移
    const offL = br.left - ir.left, offT = br.top - ir.top
    const bx0 = rect.l - offL, by0 = rect.t - offT
    const bx1 = bx0 + rect.w, by1 = by0 + rect.h
    const x0 = (bx0 / ir.width) * sz[0], x1 = (bx1 / ir.width) * sz[0]
    const y0 = (by0 / ir.height) * sz[1], y1 = (by1 / ir.height) * sz[1]
    addedPoints.value.push({ page: pageIdx, x: (x0 + x1) / 2, y: (y0 + y1) / 2, w: x1 - x0, h: y1 - y0, digit: '' })
    ElMessage.success(`已框选符号（第${pageIdx + 1}页，${Math.round(x1 - x0)}×${Math.round(y1 - y0)}pt）`)
  }
}

async function submitPhase2() {
  const kept = symbols.value.filter(s => !s._removed)
  if (!kept.length && !addedPoints.value.length) return ElMessage.warning('请至少保留一个符号或添加补漏点位')
  loading.value = true
  statusText.value = '阶段2：按确认的符号识别尺寸标注（约1~3分钟）...'
  try {
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
    const payload = {
      task_id: taskId.value,
      source_file: sourceFile.value,
      symbols: kept.map(s => ({ idx: s.idx, digit: drawMode.value === 'callout' ? (s.digit_guess || null) : undefined })),
      added_points: addedPoints.value.map(p => ({ page: p.page, x: p.x, y: p.y, w: p.w || null, h: p.h || null, digit: (p.digit !== '' && p.digit != null) ? Number(p.digit) : null })),
    }
    const resp = await fetch(`${baseUrl}/api/callouts/phase2`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(err.detail || '阶段2失败')
    }
    const d = await resp.json()
    rows.value = (d.rows || []).map((r: any) => ({ ...r, _edited: false, _confirmed: false }))
    skippedRows.value = d.skipped || []
    phase.value = 'done'
    ElMessage.success(`尺寸识别完成：${rows.value.length} 行，其中 ${rows.value.filter((r: any) => r.low_confidence).length} 行建议核对`)
  } catch (e: any) {
    error.value = e.message || '阶段2失败'
  } finally {
    loading.value = false
  }
}

async function saveForExtraction() {
  const confirmed = rows.value.filter(r => r._confirmed)
  const data = confirmed.length ? confirmed : rows.value
  if (!data.length) return ElMessage.warning('没有可保存的行')
  try {
    const res = await saveCalloutConfirm(sourceFile.value || '未命名', data.map(({ _edited, _confirmed, ...r }) => r))
    nextStepReady.value = true
    nextStepCount.value = res.saved_count
    ElMessage.success(`已保存 ${res.saved_count} 行核对尺寸。可点击下方按钮进入完整信息提取`)
  } catch (e: any) {
    ElMessage.error(e.message || '保存到后端失败')
  }
}

function goExtraction() {
  if (sourceFileObj.value) setPipelineFile(sourceFileObj.value, nextStepCount.value)
  router.push('/extraction')
}

function rowClass({ row }: any) {
  if (!row._confirmed && row.low_confidence) return 'row-low'
  if (row._confirmed) return 'row-ok'
  return ''
}

function confirmAll() {
  rows.value.forEach(r => { r._confirmed = true })
  ElMessage.success('已确认全部行')
}

// ---- 调整裁剪重读 ----
const rereadVisible = ref(false)
const rereadRow = ref<any>(null)
const rereadPage = ref(0)
const rereading = ref(false)
const rrRect = ref<{ l: number; t: number; w: number; h: number } | null>(null)
const rrBox = ref<{ x: number; y: number; w: number; h: number } | null>(null)
let rrStart: { x: number; y: number } | null = null

function openReread(row: any, fromSkipped = false) {
  rereadRow.value = row
  rereadPage.value = row.page || 0
  rrBox.value = null
  rrRect.value = null
  rereadVisible.value = true
}
function onRrDown(evt: MouseEvent) {
  if (evt.button !== 0) return
  const el = evt.currentTarget as HTMLElement
  const box = el.getBoundingClientRect()
  const img = el.querySelector('img')
  const ir = (img as HTMLElement)?.getBoundingClientRect() || box
  rrStart = { x: evt.clientX, y: evt.clientY }
  rrRect.value = { l: evt.clientX - box.left, t: evt.clientY - box.top, w: 0, h: 0 }
  ;(rrRect as any).imgRect = { left: ir.left, top: ir.top, width: ir.width, height: ir.height, boxLeft: box.left, boxTop: box.top }
  evt.preventDefault()
}
function onRrMove(evt: MouseEvent) {
  if (!rrStart || !rrRect.value) return
  const el = evt.currentTarget as HTMLElement
  const r = el.getBoundingClientRect()
  const cur = { x: evt.clientX - r.left, y: evt.clientY - r.top }
  rrRect.value = { ...rrRect.value, l: Math.min(cur.x, rrStart.x - r.left), t: Math.min(cur.y, rrStart.y - r.top),
    w: Math.abs(cur.x - (rrStart.x - r.left)), h: Math.abs(cur.y - (rrStart.y - r.top)) }
}
function onRrUp(evt: MouseEvent) {
  if (!rrStart) return
  const dist = Math.hypot(evt.clientX - rrStart.x, evt.clientY - rrStart.y)
  rrStart = null
  const rect = rrRect.value
  const meta: any = (rrRect as any).imgRect
  if (dist < 8 || !rect || rect.w < 10 || !meta) { rrRect.value = null; return }
  const sz = pageSizes.value[rereadPage.value] || [1191, 842]
  const bx0 = rect.l - (meta.boxLeft - meta.left), by0 = rect.t - (meta.boxTop - meta.top)
  const bx1 = bx0 + rect.w, by1 = by0 + rect.h
  const x0 = (bx0 / meta.width) * sz[0], x1 = (bx1 / meta.width) * sz[0]
  const y0 = (by0 / meta.height) * sz[1], y1 = (by1 / meta.height) * sz[1]
  rrBox.value = { x: (x0 + x1) / 2, y: (y0 + y1) / 2, w: x1 - x0, h: y1 - y0 }
}
async function doReread() {
  if (!rrBox.value || !rereadRow.value) return
  rereading.value = true
  try {
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
    const resp = await fetch(`${baseUrl}/api/callouts/reread`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task_id: taskId.value, page: rereadPage.value, ...rrBox.value,
        seq: rereadRow.value.序号 ?? null }),
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(err.detail || '重读失败')
    }
    const newRow = await resp.json()
    const target = rereadRow.value
    // 更新目标行（结果行就地替换字段）
    Object.assign(target, {
      ...newRow, _edited: true, _confirmed: false,
      low_confidence: newRow.low_confidence,
    })
    // 若来自skipped表：从skipped移除并加进结果行
    const si = skippedRows.value.indexOf(target)
    if (si >= 0) {
      skippedRows.value.splice(si, 1)
      rows.value.push({ ...newRow, _edited: true, _confirmed: false })
    }
    ElMessage.success(`重读成功：${newRow.标注原文}`)
    rereadVisible.value = false
  } catch (e: any) {
    ElMessage.error(e.message || '重读失败')
  } finally {
    rereading.value = false
  }
}

function exportJson() {
  const data = rows.value.map(({ _edited, _confirmed, ...r }) => r)
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'callout_result.json'
  a.click()
  URL.revokeObjectURL(a.href)
}
</script>

<style scoped>
.callout-page { display: flex; flex-direction: column; gap: 16px; min-height: auto; background: transparent; padding: 0; }
.card-header { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif; font-size: 18px; font-weight: 700; line-height: 26px; color: #1d304d; }
.gap { margin-left: 8px; }
.status-bar { margin-top: 12px; }
.annotated { margin-bottom: 16px; }
.annotated-label { font-size: 13px; line-height: 20px; color: #4f6682; margin: 8px 0 6px; }
.ann-wrap { display: inline-block; margin-right: 12px; }
.ann-box { position: relative; display: inline-block; }
.ann-box.drawing { cursor: crosshair; }
.reread-img { max-height: 62vh; }
.reread-tip { font-size: 13px; color: #4f6682; margin-bottom: 10px; line-height: 20px; }
.drag-rect { position: absolute; border: 2px dashed #e89214; background: rgba(232, 146, 20, 0.15); pointer-events: none; }
.ann-hint { font-size: 12px; line-height: 18px; color: #96530a; text-align: center; margin-top: 4px; }
.annotated-img { max-height: 420px; border: 1px solid #d5dfeb; border-radius: 4px; cursor: pointer; }
.crop-wall { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 8px; }
.crop-item { width: 110px; text-align: center; border: 1px solid #d5dfeb; border-radius: 4px; padding: 4px; }
.crop-item.pending { opacity: 0.75; }
.crop-item.removed { opacity: 0.35; text-decoration: line-through; }
.crop-item .el-image { height: 72px; width: 100%; }
.crop-point { height: 72px; display: flex; align-items: center; justify-content: center; font-size: 12px; line-height: 18px; color: #60718a; }
.crop-tag { margin-top: 2px; }
.crop-sub { font-size: 12px; line-height: 18px; color: #96530a; min-height: 14px; }
.raw { font-family: Inter, "Segoe UI", monospace; }
.hint { margin-top: 8px; font-size: 13px; line-height: 20px; color: #60718a; }
.next-step { margin-top: 14px; }
.next-btn { margin-left: 16px; }
:deep(.row-low) { background: #fff6e8 !important; }
:deep(.row-ok) { background: #e8f6f1 !important; }
</style>
