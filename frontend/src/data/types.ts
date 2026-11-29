/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 栖息地图层选材结果：海域 + 底质并用筛选后的候选与归属对照。 */
export type HabitatLayerCandidate = EntryRow & {
  版本?: string
  版本序号?: number
  系列编号?: string
  发布时间?: string
  现行版本?: boolean
  可入报告?: boolean
  正式发布?: boolean
  预览?: boolean
  选用状态?: string
  归属一致?: boolean
  归属说明?: string
  不可用原因?: string
  提醒?: string
}

export type HabitatVersionGroup = {
  系列编号: string
  图层名称: string
  覆盖海域: string
  版本: {
    id: number
    版本: string
    状态: string
    底质类型: string
    发布时间: string
    可入报告?: boolean
  }[]
  命中版本数: number
  现行发布版本: string
  跨区域同名图层: {
    id: number
    覆盖海域: string
    版本: string
    status: string
    归属一致: boolean
  }[]
}

export type HabitatSelectionResult = {
  ok: boolean
  message?: string
  items: HabitatLayerCandidate[]
  total: number
  groups?: HabitatVersionGroup[]
  notes?: string[]
  report_sea?: string
}

/** 报告里固化的栖息证据：选定当时的图层快照。 */
export type HabitatEvidence = {
  图层ID: number
  图层名称?: string
  版本: string
  版本序号?: number
  系列编号?: string
  覆盖海域: string
  底质类型: string
  发布时间?: string
  发布状态?: string
  选定时间?: string
  选定人?: string
  草稿?: boolean
  可入报告?: boolean
  预览提示?: string
  快照?: Record<string, string | null>
}

export type VerifiedEvidence = {
  证据: string
  图层名称?: string
  图层ID: number
  版本: string
  覆盖海域: string
  底质类型: string
  发布时间: string
  当前图层版本?: string
  当前图层状态?: string
  快照?: Record<string, string | null>
  提示?: string
}

export type ReviewCheck = {
  report_id: number
  report_sea: string
  status: string
  reviewable: boolean
  can_continue: boolean
  issues: string[]
  verified: VerifiedEvidence[]
  evidence_count: number
  verified_count: number
  summary: string
}

export type ReportDetail = {
  report: EntryRow & {
    栖息证据?: HabitatEvidence[]
    审定图层?: VerifiedEvidence[]
    审定核对?: ReviewCheck
    审定阻塞?: string[]
    审定时间?: string
    报告版本?: number
    修订次数?: number
  }
  check: ReviewCheck
  evidence: {
    证据: HabitatEvidence
    当前图层: HabitatLayerCandidate | null
    图层已更新: boolean
  }[]
  audit_layers: VerifiedEvidence[]
}
