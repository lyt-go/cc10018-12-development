<template>
  <section class="audit-panel" data-testid="report-audit-panel">
    <header class="panel-head">
      <h3>已审定报告回查</h3>
      <p class="panel-desc">核对报告引用的原图层版本与覆盖海域；图层后续更新不会改写此前结论。</p>
    </header>
    <label class="filter-item">
      <span>报告</span>
      <select v-model="selectedId" data-testid="audit-report-select">
        <option value="">选择报告</option>
        <option v-for="report in audited" :key="report.id" :value="String(report.id)">
          {{ report.报告标题 }}（{{ report.评价海域 }} / {{ report.status }}）
        </option>
      </select>
    </label>

    <div v-if="errorMessage" class="panel-banner error">{{ errorMessage }}</div>

    <div v-if="detail" class="audit-body" data-testid="audit-detail">
      <p class="audit-summary" data-testid="audit-summary">
        报告状态：{{ detail.report.status }} · 报告版本 V{{ detail.report.报告版本 ?? 1 }}
        <template v-if="detail.report.修订次数">· 已修订 {{ detail.report.修订次数 }} 次</template>
        <template v-if="detail.report.审定时间">· 审定于 {{ detail.report.审定时间 }}</template>
      </p>
      <p
        :class="detail.check.reviewable ? 'ok-text' : 'warn-text'"
        data-testid="audit-review-state"
      >
        {{ detail.check.reviewable ? '证据齐全，可继续审定' : '证据不足或不可信，需留在编写中补证' }}
        ——{{ detail.check.summary }}
      </p>

      <h4>审定使用的正式图层</h4>
      <table class="data-table">
        <thead>
          <tr>
            <th>图层名称</th>
            <th>引用版本</th>
            <th>覆盖海域</th>
            <th>底质类型</th>
            <th>发布时间</th>
            <th>当前图层版本</th>
            <th>提示</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in detail.check.verified"
            :key="String(item.图层ID)"
            :data-testid="`audit-layer-${item.图层ID}`"
          >
            <td>{{ item.图层名称 }}</td>
            <td>{{ item.版本 }}</td>
            <td>{{ item.覆盖海域 }}</td>
            <td>{{ item.底质类型 }}</td>
            <td>{{ item.发布时间 || '—' }}</td>
            <td>{{ item.当前图层版本 || '已归档' }}</td>
            <td class="muted">{{ item.提示 || '一致' }}</td>
          </tr>
          <tr v-if="!detail.check.verified.length">
            <td colspan="7" class="empty-state">没有可核对的正式图层证据</td>
          </tr>
        </tbody>
      </table>

      <div v-if="detail.audit_layers.length" class="snapshot-block" data-testid="audit-snapshots">
        <h4>审定时的图层快照（不随图层更新变化）</h4>
        <article v-for="layer in detail.audit_layers" :key="`snap-${layer.图层ID}`" class="snapshot-card">
          <strong>{{ layer.图层名称 }} {{ layer.版本 }}（{{ layer.覆盖海域 }}）</strong>
          <dl class="snapshot-grid">
            <template v-for="(value, key) in layer.快照 || {}" :key="key">
              <dt>{{ key }}</dt>
              <dd>{{ value ?? '—' }}</dd>
            </template>
          </dl>
          <p
            v-if="currentDrift(layer.图层ID)"
            class="warn-text"
            :data-testid="`audit-drift-${layer.图层ID}`"
          >
            {{ currentDrift(layer.图层ID) }}
          </p>
        </article>
      </div>

      <p v-if="detail.report.审定阻塞?.length" class="warn-text" data-testid="audit-blockers">
        阻塞项：{{ detail.report.审定阻塞.join('；') }}
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { loadReportDetail } from '@/api/habitat-service'
import type { EntryRow, ReportDetail } from '@/data/types'

const props = defineProps<{ reports: EntryRow[] }>()

const selectedId = ref('')
const detail = ref<ReportDetail | null>(null)
const errorMessage = ref('')

const audited = computed(() =>
  props.reports.filter((row) => ['已审定', '已发布', '编写中'].includes(String(row.status))),
)

function currentDrift(layerId: number): string {
  const row = detail.value?.evidence.find((item) => item.证据.图层ID === layerId)
  if (!row || !row.当前图层) return ''
  const current = row.当前图层
  const original = row.证据
  if (current.status !== '已发布') {
    return `当前图层状态为 ${current.status}，本报告仍引用 ${original.版本} 的审定快照`
  }
  if (current.底质类型 !== original.底质类型) {
    return `当前底质已改为 ${current.底质类型}，本报告结论仍基于 ${original.底质类型}`
  }
  if ((current.版本 ?? '') !== (original.版本 ?? '')) {
    return `当前图层已到 ${current.版本}，本报告仍引用 ${original.版本}`
  }
  return ''
}

async function load() {
  errorMessage.value = ''
  detail.value = null
  const id = Number(selectedId.value)
  if (!id) return
  try {
    detail.value = await loadReportDetail(id)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '报告回查失败'
  }
}

watch(selectedId, load)
watch(
  () => props.reports,
  () => {
    if (selectedId.value && !audited.value.some((row) => String(row.id) === selectedId.value)) {
      selectedId.value = ''
      detail.value = null
    }
  },
)
</script>

<style scoped>
.audit-panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; margin: 14px 0; }
.panel-head h3 { margin: 0 0 4px; }
.panel-desc { margin: 0 0 10px; color: var(--muted); font-size: 12px; }
.filter-item select { min-width: 240px; padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; margin-bottom: 10px; }
.audit-summary { font-size: 13px; margin: 0 0 6px; }
.audit-body h4 { margin: 12px 0 6px; font-size: 13px; }
.ok-text { color: #2e7d32; }
.warn-text { color: #b42318; }
.muted { color: var(--muted); }
.snapshot-block { display: grid; gap: 8px; }
.snapshot-card { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 12px; }
.snapshot-grid { display: grid; grid-template-columns: 110px 1fr; gap: 3px 10px; margin: 6px 0 0; }
.snapshot-grid dt { color: var(--muted); }
.snapshot-grid dd { margin: 0; }
.panel-banner.error { background: #fdecea; color: #b42318; border-radius: 6px; padding: 8px 10px; }
</style>
