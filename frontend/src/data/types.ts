/** 工作台的记录、分页结果与操作回执。 */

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
  // 仅用于登记表单的字段（默认与 fields 相同）
  formFields?: string[]
  // 详情页展示但不进入列表的字段
  detailFields?: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  // 需要先填写参数再执行的动作
  actionInputs?: Record<string, string[]>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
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
