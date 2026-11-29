/** 栖息证据相关接口：图层选材（海域+底质并用）、报告关联与审定核对。 */
import { fetchJson, request } from './client'
import type {
  HabitatEvidence,
  HabitatLayerCandidate,
  HabitatSelectionResult,
  ReportDetail,
  ReviewCheck,
} from '@/data/types'

type SelectionParams = {
  sea?: string
  substrate?: string
  name?: string
  reportId?: number | string
  includePreview?: boolean
}

export async function listHabitatCandidates(
  params: SelectionParams,
): Promise<HabitatSelectionResult> {
  const query = new URLSearchParams()
  if (params.sea) query.set('sea', params.sea)
  if (params.substrate) query.set('substrate', params.substrate)
  if (params.name) query.set('name', params.name)
  if (params.reportId !== undefined && params.reportId !== '') {
    query.set('report_id', String(params.reportId))
  }
  if (params.includePreview === false) query.set('include_preview', 'false')
  return await fetchJson<HabitatSelectionResult>(`/api/habitat_map/selectable?${query.toString()}`)
}

export async function previewLayer(layerId: number): Promise<Record<string, unknown>> {
  return await fetchJson<Record<string, unknown>>(`/api/habitat_map/${layerId}/preview`)
}

export async function listReportEvidence(reportId: number): Promise<{
  items: HabitatEvidence[]
  total: number
}> {
  return await fetchJson(`/api/assessment_report/${reportId}/habitat-evidence`)
}

export async function selectReportEvidence(
  reportId: number,
  layerId: number,
  options: { selectedBy?: string; allowDraft?: boolean } = {},
): Promise<{ ok: boolean; message: string; evidence?: HabitatEvidence; check?: ReviewCheck }> {
  const response = await request(`/api/assessment_report/${reportId}/habitat-evidence`, {
    method: 'POST',
    body: JSON.stringify({
      layer_id: layerId,
      selected_by: options.selectedBy ?? null,
      allow_draft: options.allowDraft ?? false,
    }),
  })
  return await response.json()
}

export async function removeReportEvidence(
  reportId: number,
  layerId: number,
): Promise<{ ok: boolean; message: string; check?: ReviewCheck }> {
  const response = await request(
    `/api/assessment_report/${reportId}/habitat-evidence/${layerId}`,
    { method: 'DELETE' },
  )
  return await response.json()
}

export async function loadReviewCheck(reportId: number): Promise<ReviewCheck> {
  return await fetchJson<ReviewCheck>(`/api/assessment_report/${reportId}/review-check`)
}

export async function loadReportDetail(reportId: number): Promise<ReportDetail> {
  return await fetchJson<ReportDetail>(`/api/assessment_report/${reportId}/detail`)
}

export async function reviseLayer(
  layerId: number,
  values: Record<string, string>,
): Promise<{ ok: boolean; message: string; entry: Record<string, unknown> | null }> {
  const response = await request(`/api/habitat_map/${layerId}/revision`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export function candidateLabel(item: HabitatLayerCandidate): string {
  return `${item.图层名称} ${item.版本 || ''}（${item.覆盖海域} / ${item.底质类型}）`.trim()
}
