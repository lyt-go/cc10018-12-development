<template>
  <section class="habitat-panel" data-testid="habitat-panel">
    <header class="panel-head">
      <h3>栖息证据选材</h3>
      <p class="panel-desc">
        海域与底质并用筛选；草稿和待更新内容仅可预览，只有可追溯的已发布版本能进入报告。
      </p>
    </header>

    <form class="filter-bar" data-testid="habitat-filters" @submit.prevent="search">
      <label class="filter-item">
        <span>覆盖海域</span>
        <select v-model="sea" data-testid="habitat-filter-sea">
          <option value="">全部海域</option>
          <option v-for="item in seaOptions" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <label class="filter-item">
        <span>底质类型</span>
        <select v-model="substrate" data-testid="habitat-filter-substrate">
          <option value="">全部底质</option>
          <option v-for="item in substrateOptions" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <label v-if="mode === 'report'" class="filter-item">
        <span>报告</span>
        <select v-model="reportId" data-testid="habitat-report-select">
          <option value="">不关联报告</option>
          <option v-for="report in reports" :key="report.id" :value="String(report.id)">
            {{ report.报告标题 }}（{{ report.评价海域 }} / {{ report.status }}）
          </option>
        </select>
      </label>
      <button class="btn primary" data-testid="habitat-search" type="submit">筛选图层</button>
      <label v-if="mode === 'report'" class="checkbox-item">
        <input v-model="includePreview" data-testid="habitat-include-preview" type="checkbox" />
        <span>包含预览版本</span>
      </label>
    </form>

    <div v-if="message" class="panel-banner" :class="{ error: !lastOk }" data-testid="habitat-message">
      {{ message }}
    </div>

    <ul v-if="notes.length" class="note-list" data-testid="habitat-notes">
      <li v-for="note in notes" :key="note">{{ note }}</li>
    </ul>

    <div v-if="activeReport" class="report-strip" data-testid="habitat-report-strip">
      <span>
        关联报告：{{ activeReport.报告标题 }}（评价海域 {{ activeReport.评价海域 }}，状态
        {{ activeReport.status }}）
      </span>
      <span v-if="check" :class="check.reviewable ? 'ok-text' : 'warn-text'" data-testid="habitat-check-summary">
        {{ check.reviewable ? '当前选材可以继续审定' : '当前选材不能继续审定' }}：{{ check.summary }}
      </span>
    </div>

    <div v-if="groups.length" class="group-list" data-testid="habitat-groups">
      <article v-for="group in groups" :key="group.系列编号" class="group-card">
        <div class="group-title">
          {{ group.图层名称 }} · {{ group.覆盖海域 }}
          <span class="version-badge">命中 {{ group.命中版本数 }} 个版本</span>
          <span v-if="group.现行发布版本" class="current-badge">现行发布 {{ group.现行发布版本 }}</span>
        </div>
        <p v-for="other in group.跨区域同名图层" :key="other.id" class="cross-region" data-testid="habitat-cross-region">
          同名图层在{{ other.覆盖海域 }}另有 {{ other.版本 }}（{{ other.status }}）——
          <template v-if="!other.归属一致">不属于报告海域，不能作为依据</template>
          <template v-else>归属一致，可继续核对</template>
        </p>
        <ul class="version-list">
          <li v-for="version in group.版本" :key="version.id" :data-testid="`habitat-version-${version.id}`">
            <span class="version-tag">{{ version.版本 }}</span>
            <span>{{ version.状态 }}</span>
            <span class="muted">{{ version.底质类型 }}</span>
            <span v-if="version.发布时间" class="muted">发布于 {{ version.发布时间 }}</span>
            <span v-if="!version.可入报告" class="warn-text">仅预览</span>
          </li>
        </ul>
      </article>
    </div>

    <table class="data-table">
      <thead>
        <tr>
          <th>图层名称</th>
          <th>覆盖海域</th>
          <th>底质类型</th>
          <th>版本</th>
          <th>状态</th>
          <th>发布时间</th>
          <th>选用判断</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="item in items"
          :key="String(item.id)"
          :data-testid="`habitat-candidate-${item.id}`"
          :class="{ blocked: item.可入报告 === false }"
        >
          <td>{{ item.图层名称 }}</td>
          <td>{{ item.覆盖海域 }}</td>
          <td>{{ item.底质类型 }}</td>
          <td>{{ item.版本 ?? '—' }}</td>
          <td>{{ item.status }}</td>
          <td>{{ item.发布时间 || '—' }}</td>
          <td>
            <span :class="item.可入报告 ? 'ok-text' : 'warn-text'" data-testid="habitat-verdict">
              {{ item.选用状态 }}
            </span>
            <p v-if="item.不可用原因" class="reason-text">{{ item.不可用原因 }}</p>
            <p v-if="item.提醒" class="reason-text">{{ item.提醒 }}</p>
          </td>
          <td class="row-actions">
            <button
              class="link"
              type="button"
              :data-testid="`habitat-preview-${item.id}`"
              @click="showPreview(item)"
            >
              预览
            </button>
            <button
              v-if="mode === 'report' && activeReport"
              class="link"
              type="button"
              :data-testid="`habitat-select-${item.id}`"
              @click="select(item)"
            >
              {{ item.可入报告 ? '选用为证据' : '仅预览' }}
            </button>
          </td>
        </tr>
        <tr v-if="!items.length">
          <td colspan="8" class="empty-state">没有命中海域与底质条件的图层，请调整筛选条件</td>
        </tr>
      </tbody>
    </table>

    <div v-if="previewing" class="preview-card" data-testid="habitat-preview-card">
      <h4>图层预览：{{ previewing.图层名称 }} {{ previewing.版本 }}</h4>
      <p v-if="previewing.预览提示" class="warn-text">{{ previewing.预览提示 }}</p>
      <dl class="preview-grid">
        <template v-for="(value, key) in previewFields" :key="key">
          <dt>{{ key }}</dt>
          <dd>{{ value ?? '—' }}</dd>
        </template>
      </dl>
      <button class="btn ghost" type="button" @click="previewing = null">关闭预览</button>
    </div>

    <div v-if="mode === 'report' && activeReport" class="evidence-card" data-testid="report-evidence">
      <h4>本报告已关联的栖息证据</h4>
      <ul>
        <li v-for="item in evidence" :key="item.图层ID" :data-testid="`report-evidence-${item.图层ID}`">
          {{ item.图层名称 }} {{ item.版本 }}（{{ item.覆盖海域 }} / {{ item.底质类型 }}）
          <span v-if="item.草稿" class="warn-text">仅预览，不能审定</span>
          <span v-if="item.发布状态" class="muted">· 选定当时状态 {{ item.发布状态 }}</span>
          <button
            v-if="activeReport.status === '编写中' || activeReport.status === '已提交'"
            class="link"
            type="button"
            @click="removeEvidence(item.图层ID)"
          >
            移除
          </button>
        </li>
        <li v-if="!evidence.length" class="muted">尚未选用栖息证据</li>
      </ul>
      <p v-if="check" data-testid="report-review-issues">
        审核结论：{{ check.reviewable ? '可以继续审定' : '不能继续审定' }}
        <template v-if="check.issues.length">——{{ check.issues.join('；') }}</template>
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  listHabitatCandidates,
  listReportEvidence,
  loadReviewCheck,
  previewLayer,
  removeReportEvidence,
  selectReportEvidence,
} from '@/api/habitat-service'
import type {
  EntryRow,
  HabitatEvidence,
  HabitatLayerCandidate,
  HabitatVersionGroup,
  ReviewCheck,
} from '@/data/types'

const props = withDefaults(
  defineProps<{
    mode?: 'habitat' | 'report'
    defaultSea?: string
    selectedBy?: string
  }>(),
  { mode: 'habitat', defaultSea: '', selectedBy: '' },
)

const emit = defineEmits<{ (event: 'changed', payload: { reportId?: number }): void }>()

const sea = ref(props.defaultSea)
const substrate = ref('')
const reportId = ref<string>('')
const includePreview = ref(true)
const items = ref<HabitatLayerCandidate[]>([])
const groups = ref<HabitatVersionGroup[]>([])
const notes = ref<string[]>([])
const message = ref('')
const lastOk = ref(true)
const previewing = ref<HabitatLayerCandidate | null>(null)
const reports = ref<EntryRow[]>([])
const evidence = ref<HabitatEvidence[]>([])
const check = ref<ReviewCheck | null>(null)

const activeReport = computed(
  () => reports.value.find((row) => String(row.id) === reportId.value) ?? null,
)
const seaOptions = computed(() =>
  Array.from(new Set(['黄海', '东海', '南海', '渤海', ...reports.value.map((r) => String(r.评价海域))])),
)
const substrateOptions = ['粉砂质泥', '砂质泥', '砂泥混合', '珊瑚礁', '泥质']
const PREVIEW_FIELDS = ['图层名称', '覆盖海域', '底质类型', '植被分布', '地形特征', '制图人', '更新日期', '备注说明', '版本', '状态', '发布时间']
const previewFields = computed(() => {
  const source = (previewing.value?.快照 as Record<string, unknown> | undefined) ?? previewing.value ?? {}
  return Object.fromEntries(
    PREVIEW_FIELDS.filter((field) => field in source).map((field) => [field, source[field]]),
  )
})

async function loadReports() {
  if (props.mode !== 'report') return
  try {
    const payload = await listEntries('assessment_report')
    reports.value = payload.items
  } catch {
    reports.value = []
  }
}

async function loadEvidence() {
  const id = Number(reportId.value)
  if (!id) {
    evidence.value = []
    check.value = null
    return
  }
  try {
    const payload = await listReportEvidence(id)
    evidence.value = payload.items
  } catch {
    evidence.value = []
  }
  await refreshCheck()
}

async function refreshCheck() {
  const id = Number(reportId.value)
  if (!id) {
    check.value = null
    return
  }
  try {
    check.value = await loadReviewCheck(id)
  } catch {
    check.value = null
  }
}

async function search() {
  message.value = ''
  try {
    const result = await listHabitatCandidates({
      sea: sea.value,
      substrate: substrate.value,
      reportId: props.mode === 'report' ? reportId.value : undefined,
      includePreview: props.mode === 'report' ? includePreview.value : true,
    })
    items.value = result.items || []
    groups.value = result.groups || []
    notes.value = result.notes || []
    if (result.ok === false) {
      lastOk.value = false
      message.value = result.message || '筛选失败'
    }
  } catch (error) {
    lastOk.value = false
    message.value = error instanceof Error ? error.message : '图层筛选失败'
  }
}

async function showPreview(item: HabitatLayerCandidate) {
  try {
    previewing.value = (await previewLayer(Number(item.id))) as unknown as HabitatLayerCandidate
  } catch (error) {
    lastOk.value = false
    message.value = error instanceof Error ? error.message : '预览失败'
  }
}

async function select(item: HabitatLayerCandidate) {
  const id = Number(reportId.value)
  if (!id) {
    message.value = '请先选择要关联的评价报告'
    lastOk.value = false
    return
  }
  const result = await selectReportEvidence(id, Number(item.id), {
    selectedBy: props.selectedBy,
    allowDraft: !item.可入报告,
  })
  lastOk.value = result.ok
  message.value = result.message
  if (result.check) check.value = result.check
  await loadEvidence()
  emit('changed', { reportId: id })
}

async function removeEvidence(layerId: number) {
  const id = Number(reportId.value)
  if (!id) return
  const result = await removeReportEvidence(id, layerId)
  lastOk.value = result.ok
  message.value = result.message
  if (result.check) check.value = result.check
  await loadEvidence()
  emit('changed', { reportId: id })
}

watch(reportId, async (value) => {
  if (value && !sea.value && activeReport.value) {
    sea.value = String(activeReport.value.评价海域)
  }
  await loadEvidence()
  await search()
})

watch(includePreview, () => {
  if (props.mode === 'report') void search()
})

onMounted(async () => {
  await loadReports()
  await search()
})
</script>

<style scoped>
.habitat-panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; margin: 14px 0; }
.panel-head h3 { margin: 0 0 4px; }
.panel-desc { margin: 0 0 10px; color: var(--muted); font-size: 12px; }
.filter-item select { min-width: 140px; padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; }
.checkbox-item { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
.panel-banner { background: #eef6ff; color: #1f6feb; border-radius: 6px; padding: 8px 10px; font-size: 13px; margin-bottom: 10px; }
.panel-banner.error { background: #fdecea; color: #b42318; }
.note-list { margin: 0 0 10px; padding-left: 18px; color: #8a5a00; font-size: 12px; }
.report-strip { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; background: #f6f8fb; border-radius: 6px; padding: 8px 10px; font-size: 12px; margin-bottom: 10px; }
.group-list { display: grid; gap: 8px; margin-bottom: 10px; }
.group-card { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }
.group-title { font-weight: 600; font-size: 13px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.version-badge, .current-badge { font-weight: 400; font-size: 11px; padding: 1px 6px; border-radius: 999px; background: #eef2f7; color: #475569; }
.current-badge { background: #e8f5e9; color: #2e7d32; }
.cross-region { margin: 6px 0 0; font-size: 12px; color: #b42318; }
.version-list { list-style: none; padding: 0; margin: 6px 0 0; display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; }
.version-tag { font-weight: 600; }
.muted { color: var(--muted); }
.ok-text { color: #2e7d32; }
.warn-text { color: #b42318; }
.reason-text { margin: 2px 0 0; font-size: 12px; color: #8a5a00; }
tr.blocked { background: #fffaf0; }
.preview-card, .evidence-card { margin-top: 12px; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: #fafbfc; }
.preview-card h4, .evidence-card h4 { margin: 0 0 6px; font-size: 13px; }
.preview-grid { display: grid; grid-template-columns: 120px 1fr; gap: 4px 10px; font-size: 12px; margin: 0 0 10px; }
.preview-grid dt { color: var(--muted); }
.preview-grid dd { margin: 0; }
.evidence-card ul { list-style: none; padding: 0; margin: 0; font-size: 12px; }
.evidence-card li { padding: 3px 0; }
</style>
