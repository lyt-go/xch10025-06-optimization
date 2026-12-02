<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <select v-model="currentRole" class="role-select">
          <option value="">全部角色</option>
          <option v-for="r in availableRoles" :key="r" :value="r">{{ r }}</option>
        </select>
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate" :disabled="!canCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows" :disabled="rows.length === 0">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <!-- 数据链路导航 -->
    <div v-if="crossRefs.length" class="link-nav">
      <span class="link-nav-label">数据链路：</span>
      <template v-for="(ref, i) in crossRefs" :key="ref.module">
        <span v-if="i > 0" class="link-arrow">→</span>
        <a :href="`#/${ref.module}`" class="link-tag">{{ ref.label }}</a>
      </template>
    </div>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item" :class="{ 'legend-active': item.count > 0 }">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <label class="filter-item">
        <span>状态筛选</span>
        <select v-model="filters.status" data-testid="filter-status">
          <option value="">全部状态</option>
          <option v-for="s in meta.statuses" :key="s" :value="s">{{ s }}</option>
        </select>
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>跨模块引用</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`"
            :data-status="String(row.status)" :class="{ 'row-abnormal': row.abnormal, 'row-pending': row.pending }">
          <td v-for="(column, index) in meta.fields" :key="column">
            <template v-if="index === 0">
              <button class="link detail-link" type="button" :data-testid="`detail-${row.id}`"
                      @click="toggleRowRefs(row)">{{ row[column] ?? '—' }}</button>
            </template>
            <template v-else>{{ row[column] ?? '—' }}</template>
          </td>
          <td>
            <span class="status-badge" :class="`status-${String(row.status).replace(/\s/g,'-')}`">
              {{ row.status }}
            </span>
          </td>
          <td class="cross-refs">
            <span v-if="getRowRefs(row).length" class="ref-count" @click="toggleRowRefs(row)">
              {{ getRowRefs(row).length }}个关联
            </span>
            <span v-else class="no-ref">—</span>
          </td>
          <td class="row-actions">
            <button
              v-for="action in getAvailableActions(row)"
              :key="action"
              class="link"
              :class="{ 'action-warn': isWarnAction(action), 'action-disabled': isActionDisabled(action, row) }"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              :disabled="isActionDisabled(action, row)"
              @click="openAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 3" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <!-- 登记表单 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}
            <template v-if="createWarnings[field]">
              <span class="field-warn">{{ createWarnings[field] }}</span>
            </template>
          </span>
          <input
            v-model="createValues[field]"
            :data-testid="`create-${field}`"
            :required="meta.fields.slice(0, 3).includes(field)"
            @input="onFieldChange(field)"
          />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 记录详情：跨模块关联 + 动作写入的口径字段 -->
    <div v-if="expandedRow" class="ref-panel" :data-testid="`detail-panel-${expandedRow.id}`">
      <h4>{{ meta.entity }} {{ expandedRow.id }} 详情</h4>
      <p v-if="detailLoading" class="empty-state">正在读取详情…</p>
      <template v-else>
        <dl class="detail-grid">
          <div v-for="item in detailEntries(expandedRow)" :key="item.label" class="detail-item">
            <dt>{{ item.label }}</dt>
            <dd>{{ item.value }}</dd>
          </div>
        </dl>
        <!-- 当夜群次：把原始合计与核实区间分开显示，避免把 70 当核实结果 -->
        <div v-if="nightGroup(expandedRow).recordIds.length" class="detail-block">
          <h5>当夜群次 · {{ nightGroup(expandedRow).night }}</h5>
          <p class="detail-note">
            当夜原始观测合计 {{ nightGroup(expandedRow).rawTotal || '—' }} 只（未核实不合并）；
            核实状态：<strong>{{ nightGroup(expandedRow).verified ? '已核' : '未核实' }}</strong>
            <template v-if="nightGroup(expandedRow).verified">，当夜群次 {{ nightGroup(expandedRow).interval }} 只</template>
          </p>
        </div>

        <!-- 对照追溯：已提交的对照必须能回查两份原记录和实际采用的区间 -->
        <div v-if="hasTrace(expandedRow)" class="detail-block">
          <h5>对照追溯</h5>
          <table class="data-table trace-table">
            <thead>
              <tr><th>角色</th><th>原记录</th><th>观测对象</th><th>原始只数</th><th>当夜群次区间</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="record in traceRecords(expandedRow).records" :key="`${record.role}-${record.id}`">
                <td>{{ record.role }}</td>
                <td><a :href="`#/behavior_observe?open=${record.id}`">#{{ record.id }}</a></td>
                <td>{{ record.subject }}</td>
                <td>{{ record.original }}</td>
                <td>{{ record.group || '—' }}</td>
                <td>{{ record.status }}</td>
              </tr>
            </tbody>
          </table>
          <p class="detail-note">
            采用区间：对比夜 {{ traceRecords(expandedRow).compareInterval || '—' }} 只，
            基准夜 {{ traceRecords(expandedRow).baseInterval || '—' }} 只；
            方向：<strong>{{ traceRecords(expandedRow).direction }}</strong>
            <template v-if="traceRecords(expandedRow).degree">（对比夜{{ traceRecords(expandedRow).degree }}）</template>
            <template v-if="traceRecords(expandedRow).difference">，差值 {{ traceRecords(expandedRow).difference }} 只</template>
          </p>
          <p v-if="traceRecords(expandedRow).canContinue" class="detail-ok">足以继续作对照。</p>
          <p v-else class="detail-warn">
            不足以继续对照，待补复核：{{ traceRecords(expandedRow).pending.join('；') }}
          </p>
          <p :class="traceRecords(expandedRow).coverageReady ? 'detail-ok' : 'detail-warn'">
            覆盖时段核对：{{ traceRecords(expandedRow).coverageMessage }}
            <template v-if="traceRecords(expandedRow).coverageReady">
              —— 可以先行交付覆盖结论，不必等群次方向核实。
            </template>
          </p>
        </div>

        <div v-for="item in detailObjects(expandedRow)" :key="item.label" class="detail-block">
          <h5>{{ item.label }}</h5>
          <pre class="detail-json">{{ JSON.stringify(item.value, null, 2) }}</pre>
        </div>
        <h5>跨模块关联</h5>
        <div v-if="getRowRefs(expandedRow).length" class="ref-grid">
          <div v-for="ref in getRowRefs(expandedRow)" :key="ref.module + ref.id" class="ref-card">
            <span class="ref-module">{{ ref.module }}</span>
            <span>#{{ ref.id }}</span>
            <span class="ref-status">{{ ref.status }}</span>
          </div>
        </div>
        <p v-else class="empty-state">暂无跨模块关联</p>
      </template>
      <button class="btn" @click="expandedRow = null">关闭</button>
    </div>

    <!-- 需要参数的动作用于填写审核口径，例如重合只数区间 -->
    <div v-if="actingRow" class="modal-backdrop" data-testid="action-modal">
      <form class="modal" @submit.prevent="submitAction">
        <h3>{{ actingAction }} · {{ meta.entity }} {{ actingRow.id }}</h3>
        <label v-for="field in actionInputFields(actingAction)" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="actionValues[field]" :data-testid="`action-input-${field}`" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="actingRow = null">取消</button>
          <button class="btn primary" data-testid="submit-action" type="submit">确认</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { availableRoles, useWorkbench } from '@/composables/useWorkbench'

const props = defineProps<{ moduleKey: string }>()
const {
  meta, rows, total, errorMessage, filters, filterFields, showCreate, creating,
  createValues, createWarnings, expandedRow, detailLoading, actingRow, actingAction,
  actionValues, currentRole, canCreate, crossRefs, stats, statusSummary,
  getRowRefs, toggleRowRefs, detailEntries, detailObjects, traceRecords, hasTrace,
  nightGroup, actionInputFields,
  openAction, submitAction, getAvailableActions, isWarnAction, isActionDisabled,
  onFieldChange, resetFilters, exportRows, openCreate, submitCreate, reload,
} = useWorkbench(() => props.moduleKey)
</script>

<style scoped>
.link-nav {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 8px 0 12px;
  font-size: 13px;
}
.link-nav-label { color: #50665e; }
.link-arrow { color: #94a3b8; }
.link-tag {
  background: #e6ede7;
  padding: 2px 8px;
  border-radius: 4px;
  color: #175849;
  text-decoration: none;
  font-size: 12px;
}
.link-tag:hover { background: #dce9cc; }
.detail-link { padding: 0; font-weight: 500; }
.detail-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 8px 16px; margin: 0 0 12px; }
.detail-item dt { font-size: 12px; color: #64748b; }
.detail-item dd { margin: 2px 0 0; font-size: 13px; color: #1e293b; word-break: break-all; }
.detail-block { margin: 10px 0; }
.detail-block h5, .ref-panel h5 { margin: 12px 0 6px; font-size: 13px; }
.detail-json { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px; font-size: 12px; white-space: pre-wrap; max-height: 320px; overflow: auto; }
.detail-note { font-size: 12px; color: #475569; margin: 4px 0 10px; }
.detail-ok { font-size: 12px; color: #166534; }
.detail-warn { font-size: 12px; color: #b45309; }
.trace-table { margin: 6px 0 4px; font-size: 12px; }
.role-select {
  padding: 6px 10px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  font-size: 13px;
}
.status-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 500;
}
.status-badge.status-已入库, .status-badge.status-信号正常, .status-badge.status-已归档,
.status-badge.status-已审核, .status-badge.status-已报到, .status-badge.status-已确认,
.status-badge.status-已康复, .status-badge.status-已放归, .status-badge.status-已发表,
.status-badge.status-已引用, .status-badge.status-已签发, .status-badge.status-已发布 {
  background: #dcfce7; color: #166534;
}
.status-badge.status-待登记, .status-badge.status-待部署, .status-badge.status-待调查,
.status-badge.status-待普查, .status-badge.status-待救护, .status-badge.status-待采集,
.status-badge.status-待填写, .status-badge.status-待整理, .status-badge.status-待评估,
.status-badge.status-待更新, .status-badge.status-待补充, .status-badge.status-待标注,
.status-badge.status-待复核, .status-badge.status-待分析, .status-badge.status-待立项,
.status-badge.status-待绘制 {
  background: #fef3c7; color: #92400e;
}
.status-badge.status-异常数据, .status-badge.status-需复查, .status-badge.status-需重查,
.status-badge.status-需跟进, .status-badge.status-需更新, .status-badge.status-待维修,
.status-badge.status-待更新 {
  background: #fee2e2; color: #991b1b;
}
.row-abnormal { background: #fff5f5; }
.row-pending { background: #fffbeb; }
.cross-refs { min-width: 6em; }
.ref-count {
  color: #1f6feb;
  cursor: pointer;
  font-size: 12px;
  border-bottom: 1px dashed #1f6feb;
}
.no-ref { color: #94a3b8; }
.ref-panel {
  margin: 12px 0;
  padding: 16px;
  background: #fff;
  border: 1px solid #d8dee6;
  border-radius: 8px;
}
.ref-panel h4 { margin: 0 0 10px; }
.ref-grid { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.ref-card {
  padding: 6px 10px;
  background: #f1f5f9;
  border-radius: 6px;
  font-size: 12px;
  display: flex;
  gap: 8px;
}
.ref-module { font-weight: 600; color: #175849; }
.ref-status { color: #94a3b8; }
.action-warn { color: #b42318 !important; }
.action-disabled { opacity: 0.4; cursor: not-allowed; }
.field-warn { color: #b45309; font-weight: normal; }
.legend-item { margin-right: 12px; color: #94a3b8; font-size: 12px; }
.legend-active { color: #1f2937; font-weight: 500; }
</style>