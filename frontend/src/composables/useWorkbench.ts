import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import {
  createEntry,
  downloadEntries,
  getEntry,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

export const availableRoles = ['张凤龙', '李雪茹', '陈小东', '王国栋', '刘洋', '扎西']

export const roleModules: Record<string, string[]> = {
  '张凤龙': ['species_register', 'tracking_device', 'location_record', 'migration_track', 'rescue_record', 'population_census', 'habitat_survey', 'annual_summary', 'data_analysis', 'equipment_mgmt', 'genetic_sample', 'public_education', 'cooperation_project', 'photo_archive', 'research_output'],
  '李雪茹': ['species_register', 'tracking_device', 'behavior_observe', 'population_census', 'habitat_survey', 'patrol_record', 'threat_assessment', 'genetic_sample', 'public_education', 'cooperation_project', 'research_output'],
  '陈小东': ['species_register', 'habitat_survey', 'population_census', 'patrol_record', 'threat_assessment', 'public_education', 'data_analysis', 'research_output'],
  '王国栋': ['species_register', 'tracking_device', 'migration_track', 'behavior_observe', 'habitat_survey', 'population_census', 'patrol_record', 'threat_assessment', 'public_education', 'photo_archive', 'research_output', 'cooperation_project', 'annual_summary', 'data_analysis', 'coverage_ledger'],
  '扎西': ['behavior_observe', 'observation_checkin', 'patrol_record'],
}

const linkMap: Record<string, { module: string; label: string }[]> = {
  species_register: [
    { module: 'tracking_device', label: '追踪设备' },
    { module: 'location_record', label: '位置记录' },
    { module: 'migration_track', label: '迁徙路线' },
    { module: 'annual_summary', label: '年度总结' },
  ],
  tracking_device: [
    { module: 'species_register', label: '物种登记' },
    { module: 'location_record', label: '位置记录' },
    { module: 'migration_track', label: '迁徙路线' },
  ],
  location_record: [
    { module: 'tracking_device', label: '追踪设备' },
    { module: 'migration_track', label: '迁徙路线' },
    { module: 'data_analysis', label: '数据分析' },
  ],
  migration_track: [
    { module: 'location_record', label: '位置记录' },
    { module: 'annual_summary', label: '年度总结' },
    { module: 'data_analysis', label: '数据分析' },
  ],
  rescue_record: [
    { module: 'genetic_sample', label: '遗传样本' },
    { module: 'population_census', label: '种群普查' },
  ],
  genetic_sample: [
    { module: 'rescue_record', label: '救护记录' },
    { module: 'population_census', label: '种群普查' },
    { module: 'data_analysis', label: '数据分析' },
  ],
  coverage_ledger: [
    { module: 'data_analysis', label: '数据分析' },
    { module: 'observation_checkin', label: '观测签到' },
    { module: 'behavior_observe', label: '行为观测' },
  ],
  observation_checkin: [
    { module: 'coverage_ledger', label: '覆盖核对' },
    { module: 'behavior_observe', label: '行为观测' },
  ],
  threat_assessment: [
    { module: 'patrol_record', label: '巡护记录' },
    { module: 'public_education', label: '公众宣教' },
  ],
  habitat_survey: [
    { module: 'population_census', label: '种群普查' },
    { module: 'data_analysis', label: '数据分析' },
  ],
  population_census: [
    { module: 'habitat_survey', label: '栖息地调查' },
    { module: 'data_analysis', label: '数据分析' },
    { module: 'annual_summary', label: '年度总结' },
  ],
  photo_archive: [
    { module: 'research_output', label: '研究成果' },
  ],
  research_output: [
    { module: 'photo_archive', label: '影像档案' },
    { module: 'annual_summary', label: '年度总结' },
    { module: 'cooperation_project', label: '合作项目' },
  ],
  cooperation_project: [
    { module: 'research_output', label: '研究成果' },
    { module: 'annual_summary', label: '年度总结' },
  ],
  data_analysis: [
    { module: 'behavior_observe', label: '行为观测' },
    { module: 'coverage_ledger', label: '覆盖核对' },
    { module: 'observation_checkin', label: '观测签到' },
    { module: 'population_census', label: '种群普查' },
    { module: 'habitat_survey', label: '栖息地调查' },
  ],
  behavior_observe: [
    { module: 'data_analysis', label: '数据分析' },
    { module: 'coverage_ledger', label: '覆盖核对' },
  ],
  patrol_record: [
    { module: 'threat_assessment', label: '威胁评估' },
    { module: 'public_education', label: '公众宣教' },
  ],
  annual_summary: [
    { module: 'migration_track', label: '迁徙路线' },
    { module: 'population_census', label: '种群普查' },
    { module: 'research_output', label: '研究成果' },
  ],
}

const crossValidateFields: Record<string, { module: string; field: string }> = {
  '追踪设备.佩戴对象': { module: 'species_register', field: '物种名称' },
  '位置记录.设备编号': { module: 'tracking_device', field: '设备编号' },
  '遗传样本.来源个体': { module: 'rescue_record', field: '救护对象' },
  '种群普查.普查区域': { module: 'habitat_survey', field: '调查区域' },
  '种群普查.目标物种': { module: 'species_register', field: '物种名称' },
}

export function useWorkbench(moduleKey: () => string) {
  const meta = computed(() => moduleMeta(moduleKey()))
  const rows = ref<EntryRow[]>([])
  const total = ref(0)
  const errorMessage = ref('')
  const filters = ref<Record<string, string>>({})
  const filterFields = computed(() => meta.value.fields.slice(0, 3))
  const showCreate = ref(false)
  const creating = ref(false)
  const createValues = ref<Record<string, string>>({})
  const createWarnings = ref<Record<string, string>>({})
  const expandedRow = ref<EntryRow | null>(null)
  const detailLoading = ref(false)
  const actingRow = ref<EntryRow | null>(null)
  const actingAction = ref('')
  const actionValues = ref<Record<string, string>>({})
  const currentRole = ref('')
  const route = useRoute()

  const canCreate = computed(() => {
    if (!currentRole.value) return true
    return (roleModules[currentRole.value] || []).includes(moduleKey())
  })

  const crossRefs = computed(() => linkMap[moduleKey()] || [])

  const stats = computed(() => [
    { label: meta.value.metrics[0], value: total.value },
    { label: meta.value.metrics[1], value: rows.value.filter((row) => row.status === meta.value.statuses[1]).length },
    {
      label: meta.value.metrics[2],
      value: rows.value.filter((row) => row.status === meta.value.statuses[0]).length,
    },
  ])

  const statusSummary = computed(() =>
    meta.value.statuses.map((status) => ({
      status,
      count: rows.value.filter((row) => String(row.status) === status).length,
    })),
  )

  function getRowRefs(row: EntryRow): { module: string; id: number; status: string }[] {
    const refs: { module: string; id: number; status: string }[] = []
    const crossMap = crossRefs.value
    if (!crossMap.length) return refs
    for (const link of crossMap) {
      const val = String(row[meta.value.fields[0]] ?? '')
      const matching = rows.value.filter((r) =>
        Object.values(r).some((v) => String(v).includes(val))
      )
      if (matching.length && matching[0].id !== row.id) {
        refs.push({
          module: link.label,
          id: Number(matching[0].id),
          status: String(matching[0].status),
        })
      }
    }
    return refs
  }

  async function toggleRowRefs(row: EntryRow) {
    if (expandedRow.value?.id === row.id) {
      expandedRow.value = null
      return
    }
    detailLoading.value = true
    expandedRow.value = { ...row }
    try {
      expandedRow.value = await getEntry(meta.value.key, Number(row.id))
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '业务详情读取失败'
    } finally {
      detailLoading.value = false
    }
  }

  function formatValue(value: unknown): string {
    if (typeof value === 'boolean') return value ? '是' : '否'
    if (Array.isArray(value)) {
      return value.every((item) => typeof item !== 'object')
        ? value.join('；')
        : value.map((item) => JSON.stringify(item)).join('；')
    }
    return String(value ?? '')
  }

  // 详情页只展示有内容或属于本模块说明口径的附加字段。
  function detailEntries(row: EntryRow | null): { label: string; value: string }[] {
    if (!row) return []
    const excluded = new Set([...meta.value.fields, 'id', 'status', 'pending', 'abnormal'])
    return Object.entries(row)
      .filter(([key, value]) => !excluded.has(key)
        && (typeof value !== 'object' || value === null || Array.isArray(value))
        && formatValue(value) !== '')
      .map(([label, value]) => ({ label, value: formatValue(value) }))
  }

  // 对照追溯里的原记录表，用于回查两份原记录和实际采用的区间。
  function traceRecords(row: EntryRow | null) {
    const trace = row?.对照追溯 as Record<string, unknown> | undefined
    const records = (trace?.原始记录 ?? []) as Record<string, unknown>[]
    const used = (trace?.采用区间 ?? {}) as Record<string, unknown>
    const difference = (trace?.差值 ?? null) as Record<string, unknown> | null
    const coverage = (trace?.覆盖时段核对 ?? {}) as Record<string, unknown>
    return {
      records: records.map((item) => ({
        role: String(item.role ?? ''),
        id: Number(item.id ?? 0),
        subject: String(item.观测对象 ?? ''),
        original: String(item.参与个体数 ?? ''),
        group: String(item.当夜群次区间 ?? ''),
        status: String(item.status ?? ''),
      })),
      compareInterval: String(used.对比夜 ?? ''),
      baseInterval: String(used.基准夜 ?? ''),
      direction: String(trace?.方向 ?? ''),
      degree: String(trace?.对比夜核实程度 ?? ''),
      difference: difference ? String(difference.text ?? '') : '',
      canContinue: Boolean(row?.可继续对照),
      pending: (row?.待补复核 ?? []) as string[],
      coverageReady: Boolean(row?.可交付覆盖结论),
      coverageMessage: String(coverage.message ?? ''),
    }
  }

  function hasTrace(row: EntryRow | null): boolean {
    return Boolean(row && row.对照追溯 && typeof row.对照追溯 === 'object')
  }

  function nightGroup(row: EntryRow | null) {
    const group = (row?.当夜群次 ?? {}) as Record<string, unknown>
    return {
      night: String(group.night ?? ''),
      verified: Boolean(group.verified),
      interval: String(group.interval ?? ''),
      rawTotal: String(group.raw_total ?? ''),
      recordIds: (group.record_ids ?? []) as number[],
    }
  }

  // 详情中的对象型字段单独渲染（当夜群次、对照追溯、覆盖核对内容等）。
  function detailObjects(row: EntryRow | null): { label: string; value: unknown }[] {
    if (!row) return []
    return Object.entries(row)
      .filter(([, value]) => value !== null && typeof value === 'object' && !Array.isArray(value))
      .map(([label, value]) => ({ label, value }))
  }

  function actionInputFields(action: string): string[] {
    return meta.value.actionInputs?.[action] ?? []
  }

  function openAction(action: string, row: EntryRow) {
    const fields = actionInputFields(action)
    if (!fields.length) {
      void runAction(action, row)
      return
    }
    actingRow.value = row
    actingAction.value = action
    actionValues.value = Object.fromEntries(fields.map((field) => [field, String(row[field] ?? '')]))
  }

  async function submitAction() {
    if (!actingRow.value) return
    await runAction(actingAction.value, actingRow.value, actionValues.value)
    actingRow.value = null
    actingAction.value = ''
  }

  // 可以在同一状态下反复执行/不影响主状态流转的动作。
  const repeatableActions = ['复核群次', '暂存对照', '提交对照', '交付覆盖结论', '确认免巡', '确认对照']

  function getAvailableActions(row: EntryRow): string[] {
    const current = String(row.status)
    const allActions = meta.value.actions
    const targets = meta.value.actionTargets
    const currentIndex = meta.value.statuses.indexOf(current)
    if (currentIndex < 0) return allActions
    return allActions.filter((action) => {
      const target = targets[action]
      if (!target) return false
      if (repeatableActions.includes(action)) return true
      const targetIndex = meta.value.statuses.indexOf(target)
      return targetIndex > currentIndex || action.includes('退回') || action.includes('重查') || action.includes('更新')
    })
  }

  function isWarnAction(action: string): boolean {
    return action.includes('退回') || action.includes('报修') || action.includes('重查')
  }

  function isActionDisabled(action: string, _row: EntryRow): boolean {
    const role = currentRole.value
    if (role && !(roleModules[role] || []).includes(moduleKey())) return true
    return false
  }

  function onFieldChange(field: string) {
    createWarnings.value[field] = ''
    const key = `${meta.value.name}.${field}`
    const ref = crossValidateFields[key]
    if (!ref) return
    createWarnings.value[field] = `关联模块：${ref.module}(${ref.field})`
  }

  let requestNumber = 0

  async function reload() {
    const current = ++requestNumber
    errorMessage.value = ''
    try {
      const payload = await listEntries(meta.value.key, filters.value)
      if (current !== requestNumber) return
      rows.value = payload.items
      total.value = payload.total
      const openId = Number(route.query.open)
      if (openId) {
        const target = payload.items.find((row) => Number(row.id) === openId)
        if (target && expandedRow.value?.id !== openId) await toggleRowRefs(target)
      }
    } catch (error) {
      if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
    }
  }

  function resetFilters() {
    filters.value = {}
    void reload()
  }

  async function exportRows() {
    errorMessage.value = ''
    try {
      await downloadEntries(meta.value.key, filters.value)
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '导出失败'
    }
  }

  function openCreate() {
    if (!canCreate.value) {
      errorMessage.value = `当前角色「${currentRole.value}」无权登记${meta.value.name}数据`
      return
    }
    const formFields = meta.value.formFields ?? meta.value.fields
    createValues.value = Object.fromEntries(formFields.map((field) => [field, '']))
    createWarnings.value = {}
    errorMessage.value = ''
    showCreate.value = true
  }

  async function submitCreate() {
    creating.value = true
    errorMessage.value = ''
    try {
      const result = await createEntry(meta.value.key, createValues.value)
      if (!result.ok) throw new Error(result.message)
      showCreate.value = false
      await reload()
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '登记失败'
    } finally {
      creating.value = false
    }
  }

  async function runAction(action: string, row: EntryRow, values: Record<string, string> = {}) {
    errorMessage.value = ''
    try {
      const result = await applyAction(meta.value.key, Number(row.id), action, values)
      if (!result.ok) throw new Error(result.message)
      await reload()
      if (expandedRow.value?.id === row.id) {
        expandedRow.value = await getEntry(meta.value.key, Number(row.id))
      }
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '操作失败'
    }
  }

  onMounted(reload)
  watch(moduleKey, reload)

  return {
    meta,
    rows,
    total,
    errorMessage,
    filters,
    filterFields,
    showCreate,
    creating,
    createValues,
    createWarnings,
    expandedRow,
    detailLoading,
    actingRow,
    actingAction,
    actionValues,
    currentRole,
    canCreate,
    crossRefs,
    stats,
    statusSummary,
    getRowRefs,
    toggleRowRefs,
    detailEntries,
    detailObjects,
    traceRecords,
    hasTrace,
    nightGroup,
    actionInputFields,
    openAction,
    submitAction,
    getAvailableActions,
    isWarnAction,
    isActionDisabled,
    onFieldChange,
    resetFilters,
    exportRows,
    openCreate,
    submitCreate,
    runAction,
    reload,
  }
}