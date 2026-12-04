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
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
  /** 登记表单中除列表字段外需要采集的跨模块关联字段 */
  createFields?: string[]
  /** 登记时按所填编号探查关联记录，把对方实际覆盖范围显示在表单上 */
  probe?: { field: string; module: string; label: string }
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

export type CrossModuleResult = {
  source: { module: string; id: number; entry: EntryRow | null }
  target_module: string
  link_field: string
  items: EntryRow[]
  count: number
}
