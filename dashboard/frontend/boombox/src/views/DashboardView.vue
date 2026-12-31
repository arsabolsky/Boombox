<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { SEVERITY_RANK, store } from '../store'
import { checkHealth, getUsage } from '../api'
import type { UsageSummary } from '../types'
import { dailyBuckets, duration, median, reviewMs } from '../stats'
import { isApproved, isReviewed } from '../status'
import StackedBarChart, { type Series } from '../components/charts/StackedBarChart.vue'
import HBarChart from '../components/charts/HBarChart.vue'
import SeverityBadge from '../components/SeverityBadge.vue'
import StatusBadge from '../components/StatusBadge.vue'
import { fullTime, timeAgo } from '../time'
import SortButton from '../components/SortButton.vue'
import { matchesSearch, sortTime, useTableSort } from '../tableSort'

const DAY = 86_400_000
const range = ref<7 | 14 | 30>(14)

// ---- AI cost (estimates from server/api/usage.py) ----------------------------
const usage = ref<UsageSummary | null>(null)
const usageError = ref<string | null>(null)
const PURPOSE: Record<string, string> = {
  triage: 'AI Analysis',
  fix: 'Script Generation',
  judge: 'AI Review',
}
const costColumns = [
  { key: 'purpose', label: 'Step' },
  { key: 'model', label: 'Model' },
  { key: 'calls', label: 'Calls', numeric: true },
  { key: 'tokens', label: 'Tokens (In / Out)', numeric: true },
  { key: 'cost_usd', label: 'Cost', numeric: true },
] as const
const costSort = useTableSort<(typeof costColumns)[number]['key']>('cost_usd', 'descending')
const costSearch = ref('')
const usageRows = computed(() => costSort.sort(
  (usage.value?.rows ?? []).filter((row) => matchesSearch(costSearch.value, PURPOSE[row.purpose] ?? row.purpose, row.model)),
  (row, column) => {
    if (column === 'tokens') return row.input_tokens + row.output_tokens
    if (column === 'purpose') return PURPOSE[row.purpose] ?? row.purpose
    return row[column]
  },
))
watch([range, () => store.lastLoaded], async ([days], _previous, onCleanup) => {
  let outdated = false
  onCleanup(() => { outdated = true })
  try {
    const report = await getUsage(days)
    if (outdated) return
    usage.value = report
    usageError.value = null
  } catch (e) {
    if (outdated) return
    usage.value = null
    usageError.value = e instanceof Error ? e.message : String(e)
  }
}, { immediate: true })
// AI calls cost fractions of a cent, so show 4 decimals under $1.
const money = (n: number) => (n < 1 ? `$${n.toFixed(4)}` : `$${n.toFixed(2)}`)

// ---- API health -----------------------------------------------------------
const latency = ref<number | null>(null)
const healthChecked = ref(false)
let timer: number | undefined

async function ping() {
  latency.value = await checkHealth()
  healthChecked.value = true
}
onMounted(() => {
  ping()
  timer = window.setInterval(ping, 30_000)
})
onBeforeUnmount(() => window.clearInterval(timer))

// ---- derived data ---------------------------------------------------------
const now = () => Date.now()
const createdMs = (iso: string | null) => (iso ? new Date(iso).getTime() : NaN)

const inRange = computed(() =>
  store.items.filter((r) => now() - createdMs(r.created_at) <= range.value * DAY),
)
const prevRange = computed(() =>
  store.items.filter((r) => {
    const age = now() - createdMs(r.created_at)
    return age > range.value * DAY && age <= 2 * range.value * DAY
  }),
)

const pending = computed(() => store.items.filter((r) => r.status === 'pending_review'))
const pendingCritical = computed(
  () => pending.value.filter((r) => r.severity === 'critical' || r.severity === 'high').length,
)

const reviewed = computed(() =>
  inRange.value.filter(isReviewed),
)
const approvalRate = computed(() => {
  if (reviewed.value.length === 0) return null
  return reviewed.value.filter(isApproved).length / reviewed.value.length
})

const medianDecision = computed(() =>
  median(reviewed.value.map(reviewMs).filter((v): v is number => v !== null)),
)

const alertDelta = computed(() => {
  const cur = inRange.value.length
  const prev = prevRange.value.length
  if (prev === 0) return null
  return (cur - prev) / prev
})

const oldestPending = computed(() => {
  const ages = pending.value.map((r) => now() - createdMs(r.created_at)).filter(Number.isFinite)
  return ages.length ? Math.max(...ages) : null
})

// ---- charts ---------------------------------------------------------------
const SERIES: Series[] = [
  { key: 'approved', label: 'Approved', color: 'var(--chart-approved)' },
  { key: 'denied', label: 'Denied', color: 'var(--chart-denied)' },
  { key: 'pending_review', label: 'Pending', color: 'var(--chart-pending)' },
]
const perDay = computed(() => dailyBuckets(store.items, range.value))

const SEVERITIES = ['critical', 'high', 'medium', 'low']

const severityRows = computed(() =>
  SEVERITIES.map((s) => {
    const n = inRange.value.filter((r) => r.severity === s).length
    const pct = inRange.value.length ? Math.round((n / inRange.value.length) * 100) : 0
    return { label: s, value: n, display: String(n), detail: `${pct}% of alerts` }
  }),
)

const ttdRows = computed(() =>
  SEVERITIES.map((s) => {
    const ms = reviewed.value
      .filter((r) => r.severity === s)
      .map(reviewMs)
      .filter((v): v is number => v !== null)
    const m = median(ms)
    return { label: s, value: m ?? 0, display: m === null ? '—' : duration(m), detail: `${ms.length} reviewed` }
  }),
)

const topAlerts = computed(() => {
  const counts = new Map<string, number>()
  for (const r of inRange.value) counts.set(r.title, (counts.get(r.title) ?? 0) + 1)
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([label, value]) => ({ label, value }))
})

// ---- alerts by client ------------------------------------------------------
const clientName = (r: { hostname: string | null; client_id: string | null }) =>
  r.hostname ?? (r.client_id ? r.client_id.slice(0, 8) : 'Unknown')

const alertColumns = [
  { key: 'severity', label: 'Severity' },
  { key: 'title', label: 'Alert' },
  { key: 'device', label: 'Device' },
  { key: 'status', label: 'Review' },
  { key: 'created_at', label: 'Detected', numeric: true },
] as const
const alertSearch = ref('')
const alertSeverity = ref('')
const alertSort = useTableSort<(typeof alertColumns)[number]['key']>('created_at', 'descending')
const recentAlerts = computed(() => {
  const matching = inRange.value.filter((row) =>
    (!alertSeverity.value || row.severity === alertSeverity.value) &&
    matchesSearch(alertSearch.value, row.title, clientName(row)),
  )
  const recent = [...matching].sort((a, b) => (sortTime(b.created_at) ?? 0) - (sortTime(a.created_at) ?? 0)).slice(0, 10)
  return alertSort.sort(recent, (row, column) => {
    if (column === 'severity') return SEVERITY_RANK[row.severity]
    if (column === 'device') return clientName(row)
    if (column === 'created_at') return sortTime(row.created_at)
    return column === 'status' && isApproved(row) ? 'approved' : row[column]
  })
})

const clientRows = computed(() => {
  const counts = new Map<string, number>()
  for (const r of inRange.value) counts.set(clientName(r), (counts.get(clientName(r)) ?? 0) + 1)
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([label, value]) => ({ label, value }))
})

const pct = (v: number | null) => (v === null ? '—' : `${Math.round(v * 100)}%`)
</script>

<template>
  <div class="dash">
    <div class="statusbar">
      <span
        class="health"
        :class="latency !== null ? 'health--up' : healthChecked ? 'health--down' : ''"
      >
        <span class="health__icon" aria-hidden="true">{{ latency !== null ? '●' : '▲' }}</span>
        <template v-if="!healthChecked">Checking API…</template>
        <template v-else-if="latency !== null">API online · {{ latency }} ms</template>
        <template v-else>API unreachable{{ store.usingMock ? ' · showing demo data' : '' }}</template>
      </span>
      <span v-if="store.lastLoaded" class="muted">
        Refreshed {{ store.lastLoaded.toLocaleTimeString() }}
      </span>

      <div class="range" role="group" aria-label="Time Range">
        <button
          v-for="d in [7, 14, 30] as const"
          :key="d"
          type="button"
          :aria-pressed="range === d"
          :class="{ active: range === d }"
          @click="range = d"
        >
          {{ d }}d
        </button>
      </div>
    </div>

    <div class="tiles">
      <div class="tile">
        <div class="tile__label">Pending Review</div>
        <div class="tile__value">{{ pending.length }}</div>
        <div class="tile__sub">
          {{ pendingCritical }} high/critical ·
          oldest {{ oldestPending === null ? '—' : duration(oldestPending) }}
        </div>
      </div>
      <div class="tile">
        <div class="tile__label">Alerts, Last {{ range }} Days</div>
        <div class="tile__value">{{ inRange.length }}</div>
        <div class="tile__sub">
          <template v-if="alertDelta === null">no prior period to compare</template>
          <template v-else>
            {{ alertDelta >= 0 ? '▲' : '▼' }} {{ Math.abs(Math.round(alertDelta * 100)) }}% vs previous {{ range }}d
          </template>
        </div>
      </div>
      <div class="tile">
        <div class="tile__label">Approval Rate</div>
        <div class="tile__value">{{ pct(approvalRate) }}</div>
        <div class="tile__sub">of {{ reviewed.length }} fixes reviewed</div>
      </div>
      <div class="tile">
        <div class="tile__label">Median Time to Decide</div>
        <div class="tile__value">{{ medianDecision === null ? '—' : duration(medianDecision) }}</div>
        <div class="tile__sub">alert created → decision</div>
      </div>
    </div>

    <div class="panels">
      <section class="panel panel--wide">
        <header class="panel__head">
          <h2>Alerts per Day</h2>
          <span class="muted">by current status</span>
        </header>
        <StackedBarChart :data="perDay as unknown as Record<string, unknown>[]" :series="SERIES" label-key="label" />
      </section>

      <section class="panel panel--wide">
        <header class="panel__head">
          <h2>AI Cost</h2>
          <span class="muted">last {{ range }} days · estimates from token counts</span>
        </header>
        <p v-if="usageError" class="muted">{{ usageError }}</p>
        <p v-else-if="!usage || !usage.rows.length" class="muted">No AI calls in this range.</p>
        <template v-else>
        <input v-model="costSearch" class="table-search dashboard-table-filter" type="search" placeholder="Filter step or model…" aria-label="Filter AI Cost" />
        <div class="table-scroll" tabindex="0" role="region" aria-label="AI Cost Table">
        <table class="table">
          <thead>
            <tr>
              <th v-for="column in costColumns" :key="column.key" scope="col"
                :class="{ num: 'numeric' in column }" :aria-sort="costSort.directionFor(column.key)"
                :title="column.key === 'tokens' ? 'Sort by total input and output tokens' : undefined">
                <SortButton :label="column.label" :direction="costSort.directionFor(column.key)"
                  @sort="costSort.change(column.key, 'numeric' in column ? 'descending' : 'ascending')" />
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in usageRows" :key="`${r.purpose}:${r.model}`">
              <td>{{ PURPOSE[r.purpose] ?? r.purpose }}</td>
              <td class="mono">{{ r.model }}</td>
              <td class="num">{{ r.calls.toLocaleString() }}</td>
              <td class="num">{{ r.input_tokens.toLocaleString() }} / {{ r.output_tokens.toLocaleString() }}</td>
              <td class="num">{{ money(r.cost_usd) }}</td>
            </tr>
            <tr v-if="!usageRows.length"><td colspan="5">No AI calls match your search.</td></tr>
          </tbody>
          <tfoot v-if="usageRows.length">
            <tr class="total">
              <td colspan="4">{{ costSearch.trim() ? 'Filtered Total' : 'Total' }}</td>
              <td class="num">{{ money(costSearch.trim() ? usageRows.reduce((total, row) => total + row.cost_usd, 0) : usage.total_cost_usd) }}</td>
            </tr>
          </tfoot>
        </table>
        </div>
        </template>
        <p v-if="usage && usage.rows.length" class="muted averages">
          <span v-if="usage.per_fix_usd !== null">
            <strong>{{ money(usage.per_fix_usd) }}</strong> per fix, including AI Review
          </span>
          <span v-if="usage.triage_per_client_hour_usd !== null">
            <strong>{{ money(usage.triage_per_client_hour_usd) }}</strong> in AI Analysis per device per hour
          </span>
        </p>
      </section>

      <section class="panel panel--wide">
        <header class="panel__head">
          <h2>Recent Alerts</h2>
          <span class="muted">Up to 10 matching alerts</span>
        </header>
        <div class="dashboard-table-filter">
          <input v-model="alertSearch" class="table-search" type="search" placeholder="Search alert or device…" aria-label="Search Recent Alerts" />
          <select v-model="alertSeverity" class="table-search" aria-label="Recent Alert Severity">
            <option value="">All Severities</option>
            <option v-for="level in SEVERITIES" :key="level" :value="level">{{ level[0]?.toUpperCase() }}{{ level.slice(1) }}</option>
          </select>
        </div>
        <div class="table-scroll" tabindex="0" role="region" aria-label="Recent Alerts Table">
        <table class="table">
          <thead>
            <tr>
              <th v-for="column in alertColumns" :key="column.key" scope="col" :class="{ num: 'numeric' in column }" :aria-sort="alertSort.directionFor(column.key)">
                <SortButton :label="column.label" :direction="alertSort.directionFor(column.key)"
                  @sort="alertSort.change(column.key, column.key === 'created_at' ? 'descending' : 'ascending')" />
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in recentAlerts" :key="r.id" class="alert-row">
              <td><SeverityBadge :severity="r.severity" /></td>
              <td class="alert-title">
                <a
                  v-if="r.status === 'pending_review' || isReviewed(r)"
                  class="table-row-action"
                  :href="`#/${isReviewed(r) ? 'backlog' : 'review'}?fix=${r.id}`"
                >{{ r.title }}</a>
                <span v-else>{{ r.title }}</span>
              </td>
              <td><strong>{{ clientName(r) }}</strong></td>
              <td><StatusBadge :status="r.status === 'executed' ? 'approved' : r.status" /></td>
              <td class="num muted" :title="fullTime(r.created_at)">{{ timeAgo(r.created_at) }}</td>
            </tr>
            <tr v-if="!recentAlerts.length"><td colspan="5">No alerts match these filters.</td></tr>
          </tbody>
        </table>
        </div>
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2>Alerts by Client</h2>
          <span class="muted">top 6</span>
        </header>
        <HBarChart :rows="clientRows" empty-text="No alerts in this range." />
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2>Severity Mix</h2>
          <span class="muted">alerts</span>
        </header>
        <HBarChart :rows="severityRows" capitalize />
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2>Time to Decide</h2>
          <span class="muted">median, by severity</span>
        </header>
        <HBarChart :rows="ttdRows" capitalize empty-text="No reviewed alerts in this range." />
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2>Most Frequent Alerts</h2>
          <span class="muted">top 6</span>
        </header>
        <HBarChart :rows="topAlerts" empty-text="No alerts in this range." />
      </section>

    </div>
  </div>
</template>

<style scoped>
.dashboard-table-filter { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.dash {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.statusbar {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
  font-size: 0.8rem;
}
.muted {
  color: var(--muted);
  font-size: 0.78rem;
}
.muted strong {
  color: var(--text);
}
.health {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
}
.health--up .health__icon {
  color: var(--status-approved);
}
.health--down .health__icon {
  color: var(--status-pending);
}
.range {
  margin-left: auto;
  display: flex;
  gap: 2px;
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 3px;
  border-radius: 8px;
}
.range button {
  background: none;
  border: none;
  color: var(--muted);
  font: inherit;
  font-size: 0.78rem;
  padding: 4px 10px;
  border-radius: 6px;
  cursor: pointer;
}
.range button.active {
  background: color-mix(in srgb, var(--accent) 18%, transparent);
  color: var(--text);
}
.tiles {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}
.tile,
.panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 20px;
  min-width: 0;
}
.tile__label {
  font-size: 0.78rem;
  color: var(--muted);
  font-weight: 500;
}
.tile__value {
  font-size: 2rem;
  font-weight: 700;
  line-height: 1.2;
  margin-top: 4px;
}
.tile__sub {
  font-size: 0.74rem;
  color: var(--muted);
  margin-top: 2px;
}
.panels {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}
.panel--wide {
  grid-column: 1 / -1;
}
.panel__head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 12px;
}
.panel__head h2 {
  font-size: 0.9rem;
  margin: 0;
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.82rem;
}
.table th {
  text-align: left;
  font-size: 0.7rem;
  letter-spacing: 0.04em;
  color: var(--muted);
  font-weight: 600;
  padding: 6px 6px;
  border-bottom: 1px solid var(--border);
}
.table td {
  padding: 7px 6px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 55%, transparent);
}
.alert-row { position: relative; }
.alert-row:has(a):hover { background: color-mix(in srgb, var(--accent) 7%, var(--surface)); }
.alert-title {
  font-weight: 600;
  overflow-wrap: anywhere;
}
.table tr:last-child td {
  border-bottom: none;
}
.num,
.table th.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
@media (max-width: 900px) {
  .tiles {
    grid-template-columns: repeat(2, 1fr);
  }
  .panels {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 460px) {
  .tiles { grid-template-columns: 1fr; }
  .table { min-width: 410px; }
  .panel { padding: 12px; }
}
.averages {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 24px;
  margin: 12px 0 0;
}
.averages strong {
  color: var(--text);
}
.total td {
  font-weight: 600;
  border-top: 1px solid var(--border);
}
.mono {
  font-family: var(--mono);
  font-size: 0.8rem;
}
</style>
