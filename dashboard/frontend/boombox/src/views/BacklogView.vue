<script setup lang="ts">
import SortButton from '../components/SortButton.vue'
import { sortTime, useTableSort } from '../tableSort'
import { computed, ref, watch } from 'vue'
import { refreshRemediation, SEVERITY_RANK, store } from '../store'
import { fullTime, timeAgo } from '../time'
import { isApproved, isReviewed } from '../status'
import { EXECUTION_LABEL, executionState, type ExecutionState } from '../execution'
import SeverityBadge from '../components/SeverityBadge.vue'
import StatusBadge from '../components/StatusBadge.vue'
import SelectionRow from '../components/SelectionRow.vue'
import { openLinkedFix, useInspector } from '../useInspector'
import RemediationDetail from '../components/RemediationDetail.vue'

type Decision = 'all' | 'approved' | 'denied'

const decision = ref<Decision>('all')
const execution = ref<ExecutionState | 'all'>('all')
const severity = ref<string>('all')
const client = ref<string>('all')
const query = ref('')
const columns = [
  { key: 'status', label: 'Review' },
  { key: 'severity', label: 'Severity' },
  { key: 'title', label: 'Alert' },
  { key: 'device', label: 'Device' },
  { key: 'execution', label: 'Run Status' },
  { key: 'reviewed_at', label: 'Reviewed' },
] as const
const fixSort = useTableSort<(typeof columns)[number]['key']>('reviewed_at', 'descending')
const panelId = 'fix-history-detail'
const { selectedId, select, close } = useInspector<number>(panelId)
// Opening a fix re-reads its latest review and execution information.
watch(selectedId, (id) => id !== null && refreshRemediation(id))

const reviewed = computed(() =>
  store.items.filter(isReviewed),
)


/** Display name for a remediation's client: hostname, else a short client_id. */
const clientLabel = (r: { hostname: string | null; client_id: string | null }) =>
  r.hostname ?? (r.client_id ? r.client_id.slice(0, 8) : '')

const clients = computed(() =>
  [...new Set(reviewed.value.map(clientLabel).filter(Boolean))].sort(),
)

const rows = computed(() => {
  const q = query.value.trim().toLowerCase()
  const matching = reviewed.value
    .filter((r) => decision.value === 'all' || (decision.value === 'approved' ? isApproved(r) : r.status === decision.value))
    .filter((r) => execution.value === 'all' || executionState(r) === execution.value)
    .filter((r) => severity.value === 'all' || r.severity === severity.value)
    .filter((r) => client.value === 'all' || clientLabel(r) === client.value)
    .filter(
      (r) =>
        !q ||
        r.title.toLowerCase().includes(q) ||
        String(r.event_id).includes(q) ||
        String(r.id).includes(q) ||
        clientLabel(r).toLowerCase().includes(q) ||
        (r.client_id ?? '').toLowerCase().includes(q),
    )
  return fixSort.sort(matching, (fix, column) => {
    if (column === 'status') return isApproved(fix) ? 'Approved' : 'Denied'
    if (column === 'severity') return SEVERITY_RANK[fix.severity]
    if (column === 'device') return clientLabel(fix)
    if (column === 'execution') return EXECUTION_LABEL[executionState(fix)]
    if (column === 'reviewed_at') return sortTime(fix.reviewed_at)
    return fix.title
  })
})

const counts = computed(() => ({
  all: reviewed.value.length,
  approved: reviewed.value.filter(isApproved).length,
  denied: reviewed.value.filter((r) => r.status === 'denied').length,
}))

openLinkedFix(() => reviewed.value.map((fix) => fix.id), select)

const selected = computed(
  () => store.items.find((r) => r.id === selectedId.value) ?? null,
)

const DECISIONS: { key: Decision; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'approved', label: 'Approved' },
  { key: 'denied', label: 'Denied' },
]

function exportCsv() {
  const header = [
    'fix_id', 'event_id', 'device', 'title', 'severity', 'review_status',
    'run_status', 'created_at', 'reviewed_at', 'delivered_at', 'reported_at', 'exit_code',
  ]
  function csvCell(value: string | number | null | undefined) {
    let text = String(value ?? '')
    // Spreadsheet programs can interpret endpoint-supplied text as a formula.
    if (typeof value === 'string' && /^\s*[=+@-]/.test(value)) text = "'" + text
    return '"' + text.replace(/"/g, '""') + '"'
  }
  const lines = [
    header.join(','),
    ...rows.value.map((fix) => [
      fix.id, fix.event_id, fix.hostname, fix.title, fix.severity,
      isApproved(fix) ? 'approved' : fix.status, executionState(fix),
      fix.created_at, fix.reviewed_at, fix.delivered_at, fix.reported_at, fix.exit_code,
    ].map(csvCell).join(',')),
  ]
  const blob = new Blob([lines.join('\n')], { type: 'text/csv' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'boombox-fix-history.csv'
  a.click()
  URL.revokeObjectURL(a.href)
}
</script>

<template>
  <div class="grid">
    <section :id="`${panelId}-list`" tabindex="-1" class="left" aria-label="Fix History">
      <div class="filters">
        <div class="tabs" role="group" aria-label="Review Decision">
          <button
            v-for="d in DECISIONS"
            :key="d.key"
            type="button"
            class="tab"
            :aria-pressed="decision === d.key"
            :class="{ 'tab--active': decision === d.key }"
            @click="decision = d.key"
          >
            {{ d.label }}
            <span class="tab__count">{{ counts[d.key] }}</span>
          </button>
        </div>

        <select v-model="execution" class="control" aria-label="Execution Status">
          <option value="all">All Execution States</option>
          <option v-for="(label, state) in EXECUTION_LABEL" :key="state" :value="state">{{ label }}</option>
        </select>

        <select v-model="severity" class="control" aria-label="Severity">
          <option value="all">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>

        <select v-model="client" class="control" aria-label="Device">
          <option value="all">All Devices</option>
          <option v-for="c in clients" :key="c" :value="c">{{ c }}</option>
        </select>

        <input
          v-model="query"
          class="control control--search"
          type="search"
          aria-label="Search Fix History"
          placeholder="Search title, device, or ID…"
        />

        <button type="button" class="control control--btn" :disabled="rows.length === 0" @click="exportCsv">
          Export CSV
        </button>
      </div>

      <p v-if="store.loading" class="loading">Loading history…</p>

      <div v-else class="table">
        <div class="table__head">
          <SortButton v-for="column in columns" :key="column.key" :label="column.label"
            :direction="fixSort.directionFor(column.key)" @sort="fixSort.change(column.key, column.key === 'reviewed_at' ? 'descending' : 'ascending')" />
        </div>

        <p v-if="rows.length === 0" class="empty">No reviewed fixes match these filters.</p>

        <SelectionRow
          v-for="r in rows"
          :key="r.id"
          class="row"
          :selected="r.id === selectedId"
          :controls="panelId"
          @select="select(r.id, $event)"
        >
          <span><StatusBadge :status="r.status === 'executed' ? 'approved' : r.status" /></span>
          <span><SeverityBadge :severity="r.severity" /></span>
          <span class="title">
            <span class="title__text">{{ r.title }}</span>
          </span>
          <span class="col-client">
            <span v-if="clientLabel(r)" class="client">{{ clientLabel(r) }}</span>
            <span v-else class="muted">—</span>
          </span>
          <span class="run-state" :data-state="executionState(r)">
            <span class="row__mobile-label">Execution</span>
            {{ EXECUTION_LABEL[executionState(r)] }}
          </span>
          <span class="col-when muted num" :title="fullTime(r.reviewed_at)">
            {{ timeAgo(r.reviewed_at) }}
          </span>
        </SelectionRow>
      </div>
      <p class="footnote">Showing {{ rows.length }} of {{ reviewed.length }} reviewed fixes.</p>
    </section>

    <section class="right">
      <RemediationDetail
        :id="panelId"
        :item="selected"
        :busy="store.busy"
        empty-message="Select a fix to see the review decision, run status, and available output."
        @close="close"
      />
    </section>
  </div>
</template>

<style scoped>
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 400px;
  gap: 20px;
  align-items: start;
}
.left,
.right {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}
.filters {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
}
.tabs {
  display: flex;
  gap: 4px;
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 4px;
  border-radius: 10px;
}
.tab {
  background: transparent;
  border: none;
  color: var(--muted);
  padding: 6px 12px;
  border-radius: 7px;
  cursor: pointer;
  font: inherit;
  font-size: 0.84rem;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 7px;
}
.tab--active {
  background: color-mix(in srgb, var(--accent) 16%, transparent);
  color: var(--text);
}
.tab__count {
  font-size: 0.7rem;
  background: color-mix(in srgb, var(--border) 80%, transparent);
  padding: 1px 7px;
  border-radius: 999px;
}
.control {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text);
  font: inherit;
  font-size: 0.84rem;
  padding: 8px 10px;
}
.control:focus {
  border-color: var(--accent);
}
.control--search {
  flex: 1;
  min-width: 160px;
}
.control--btn {
  cursor: pointer;
}
.control--btn:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent);
}
.control--btn:disabled {
  opacity: 0.5;
  cursor: default;
}
.table {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
}
.table__head,
.row {
  display: grid;
  grid-template-columns: 5.5rem 5.75rem minmax(105px, 1fr) minmax(80px, .55fr) minmax(88px, .45fr) minmax(76px, .4fr);
  column-gap: 12px;
  align-items: center;
  padding: 11px 14px;
  text-align: left;
}
.table__head {
  font-size: 0.72rem;
  letter-spacing: 0.04em;
  color: var(--muted);
  border-bottom: 1px solid var(--border);
  background: color-mix(in srgb, var(--border) 25%, transparent);
}
.row {
  font-size: 0.85rem;
}
.title {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.title__text {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.col-client {
  min-width: 0;
}
.run-state {
  font-size: 0.77rem;
  color: var(--muted);
}
.run-state[data-state='failed'] { color: var(--status-denied); }
.run-state[data-state='succeeded'] { color: var(--status-approved); }
.run-state[data-state='delivered'] { color: var(--status-pending); }
.row__mobile-label {
  display: none;
}
.client {
  display: block;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mono {
  font-family: var(--mono);
}
.muted {
  color: var(--muted);
}
.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.empty,
.loading {
  padding: 40px;
  text-align: center;
  color: var(--muted);
}
.footnote {
  margin: 0;
  font-size: 0.75rem;
  color: var(--muted);
}
@media (max-width: 1180px) {
  .grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 720px) {
  .table__head {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
  }
  .row {
    grid-template-columns: auto auto minmax(0, 1fr);
  }
  .title {
    grid-column: 1 / -1;
  }
  .col-client { grid-column: span 2; }
  .col-when { min-width: 0; overflow-wrap: anywhere; }
  .title__text { white-space: normal; overflow-wrap: anywhere; }
  .client { white-space: normal; overflow-wrap: anywhere; }
  .run-state {
    overflow-wrap: anywhere;
    text-align: right;
  }
  .row__mobile-label {
    display: block;
    color: var(--muted);
    font-size: 0.67rem;
  }
}
</style>
