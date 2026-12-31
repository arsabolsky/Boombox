<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import ClientPanel from '../components/ClientPanel.vue'
import RemediationExecution from '../components/RemediationExecution.vue'
import SortButton from '../components/SortButton.vue'
import { matchesSearch, sortTime, useTableSort } from '../tableSort'
import { getQueryHistory, getQueryReport } from '../api'
import { cellText, compareQueryRows } from '../queryComparison'
import { ACTIVITY_LABEL, buildDeviceActivity, type DeviceActivity } from '../deviceActivity'
import { assess, HEALTH_LABEL } from '../health'
import { isApproved } from '../status'
import { store } from '../store'
import { fullTime, timeAgo } from '../time'
import type { Endpoint, QueryHistory, QueryReport } from '../types'

const props = defineProps<{ device: Endpoint; linkedFix: number | null }>()
const section = ref<'activity' | 'settings'>('activity')
const search = ref('')
const resultSearch = ref('')
const activityColumns = [
  { key: 'time', label: 'Time (UTC)' },
  { key: 'event', label: 'Event' },
  { key: 'title', label: 'Details' },
] as const
const activitySort = useTableSort<(typeof activityColumns)[number]['key']>('time', 'descending')
const resultSort = useTableSort<string>('')
const kind = ref<DeviceActivity['kind'] | ''>('')
const queryFilter = ref('')
const windowDays = ref(7)
const selectedId = ref('')
const selectedQueryIndex = ref(0)
const showUnchanged = ref(false)
const detailHeading = ref<HTMLElement | null>(null)
const detailId = 'device-activity-detail'
const analysisLabels = { completed: 'Completed', pending: 'Pending', unavailable: 'Unavailable', failed: 'Failed' }
const history = ref<QueryHistory>({ reports: [], changes: [], next_before: null })
const reportCache = reactive(new Map<number, QueryReport>())
const historyError = ref('')
const detailError = ref('')
const historyLoading = ref(false)

function mergeById<T extends { id: number }>(existing: T[], incoming: T[]) {
  return [...new Map([...existing, ...incoming].map((item) => [item.id, item])).values()]
}

async function loadHistory(older = false) {
  if (store.usingMock || historyLoading.value) return
  const before = older ? history.value.next_before : null
  if (older && before === null) return
  historyLoading.value = true
  try {
    const page = await getQueryHistory(props.device.client_id, before ?? undefined)
    const current = history.value
    const hadReports = current.reports.length > 0
    history.value = {
      reports: mergeById(current.reports, page.reports),
      changes: mergeById(current.changes, page.changes),
      next_before: older || !hadReports ? page.next_before : current.next_before,
    }
    historyError.value = ''
  } catch {
    historyError.value = 'Query history could not be loaded. Refresh to try again.'
  } finally {
    historyLoading.value = false
  }
}

let historyTimer: ReturnType<typeof setInterval>
onMounted(() => {
  void loadHistory()
  historyTimer = setInterval(loadHistory, 10_000)
})
onBeforeUnmount(() => clearInterval(historyTimer))
watch(() => store.lastLoaded, () => void loadHistory())

async function loadReport(id: number) {
  const cached = reportCache.get(id)
  if (cached && cached.triage_status !== 'pending') return cached
  const report = await getQueryReport(props.device.client_id, id)
  reportCache.set(id, report)
  return report
}

const status = computed(() => assess(props.device))
const pending = computed(() =>
  props.device.pending_critical + props.device.pending_high + props.device.pending_medium + props.device.pending_low,
)
const activity = computed(() => buildDeviceActivity(props.device, store.items, history.value))
const queryNames = computed(() => [
  ...new Set(history.value.reports.flatMap((report) => report.query_summary.map((query) => query.name))),
].sort())
function hasQuery(item: DeviceActivity, queryName: string) {
  if (!queryName) return true
  if (item.kind === 'report') return item.report.query_summary.some((query) => query.name === queryName)
  return item.kind === 'change' && item.change.query_name === queryName
}
const filtered = computed(() => {
  const cutoff = windowDays.value ? Date.now() - windowDays.value * 86_400_000 : 0
  const rows = activity.value.filter((item) =>
    (!kind.value || item.kind === kind.value) &&
    Date.parse(item.at) >= cutoff &&
    hasQuery(item, queryFilter.value) &&
    matchesSearch(search.value, item.event, item.title, item.detail, ACTIVITY_LABEL[item.kind]),
  )
  return activitySort.sort(rows, (item, column) => column === 'time' ? sortTime(item.at) : item[column])
})
const selected = computed(() => activity.value.find((item) => item.id === selectedId.value))
const selectedReport = computed(() =>
  selected.value?.kind === 'report' ? reportCache.get(selected.value.report.id) : undefined,
)
const query = computed(() => selectedReport.value?.results[selectedQueryIndex.value])
const columns = computed(() => [...new Set(query.value?.rows?.flatMap(Object.keys) ?? [])])
const numericColumns = computed(() => columns.value.filter((column) => query.value?.rows?.every((row) => {
  const value = row[column]
  return value == null || (['number', 'string'].includes(typeof value) &&
    String(value).trim() !== '' && Number.isFinite(Number(value)))
})))
const queryRows = computed(() => resultSort.sort(
  query.value?.rows?.filter((row) => matchesSearch(resultSearch.value, ...Object.values(row).map(cellText))) ?? [],
  (row, column) => {
    const value = row[column]
    return value != null && numericColumns.value.includes(column) ? Number(value) : cellText(value)
  },
))
const change = computed(() => selected.value?.kind === 'change' ? selected.value.change : undefined)
const comparedReports = computed(() => {
  const item = change.value
  if (!item) return []
  return [
    { key: 'previous', label: 'Previous Report', id: item.previous_report_id },
    { key: 'current', label: 'New Report', id: item.current_report_id },
  ].map((side) => {
    const report = reportCache.get(side.id)
    const query = report?.results.find((entry) => entry.name === item.query_name)
    return { ...side, report, query }
  })
})
const comparisonRows = computed(() => {
  const item = change.value
  const [previous, current] = comparedReports.value
  if (!item || !previous?.query || !current?.query || previous.query.error || current.query.error) return null
  return compareQueryRows(previous.query.rows ?? [], current.query.rows ?? [], item.comparison_keys)
})
const changedRows = computed(() => comparisonRows.value?.filter((row) => row.label !== 'Unchanged') ?? [])
const unchangedCount = computed(() => (comparisonRows.value?.length ?? 0) - changedRows.value.length)
const visibleComparisonRows = computed(() => showUnchanged.value ? comparisonRows.value : changedRows.value)

watch(() => selected.value?.id, async (_id, _previous, onCleanup) => {
  selectedQueryIndex.value = 0
  showUnchanged.value = false
  detailError.value = ''
  const entry = selected.value
  let current = true
  onCleanup(() => { current = false })
  try {
    if (entry?.kind === 'report') {
      const report = await loadReport(entry.report.id)
      if (current && queryFilter.value) {
        const index = report.results.findIndex((result) => result.name === queryFilter.value)
        if (index >= 0) selectedQueryIndex.value = index
      }
    }
    if (entry?.kind === 'change') await Promise.all([
      loadReport(entry.change.previous_report_id), loadReport(entry.change.current_report_id),
    ])
  } catch {
    if (current) detailError.value = 'The query report could not be loaded.'
  }
})
watch(query, () => { resultSearch.value = '' })

// A linked fix selects its latest activity on this device. Reopening the inventory is always an option.
const linkedActivity = computed(() =>
  activity.value.find((entry) => entry.kind === 'fix' && entry.fix.id === props.linkedFix),
)
watch(() => linkedActivity.value?.id, () => {
  if (linkedActivity.value) reveal(linkedActivity.value)
}, { immediate: true })

async function select(id: string) {
  selectedId.value = id
  await nextTick()
  detailHeading.value?.focus()
}

async function closeDetails() {
  const id = selectedId.value
  selectedId.value = ''
  await nextTick()
  const row = document.getElementById(`activity-${id}`)
  const fallback = document.getElementById('activity-heading')
  if (row) row.focus()
  else fallback?.focus()
}

function reveal(item: DeviceActivity) {
  section.value = 'activity'
  if (kind.value && kind.value !== item.kind) kind.value = ''
  if (!hasQuery(item, queryFilter.value)) queryFilter.value = ''
  if (!matchesSearch(search.value, item.event, item.title, item.detail, ACTIVITY_LABEL[item.kind])) search.value = ''
  if (windowDays.value && Date.parse(item.at) < Date.now() - windowDays.value * 86_400_000) windowDays.value = 0
  select(item.id)
}

function openReport(id: number) {
  const report = reportCache.get(id)
  if (!report) return
  if (!history.value.reports.some((entry) => entry.id === id)) {
    history.value.reports.push({
      id: report.id, received_at: report.received_at, triage_status: report.triage_status,
      query_summary: report.results.map((entry) => ({
        name: entry.name, row_count: entry.rows?.length ?? 0, failed: Boolean(entry.error),
      })),
    })
  }
  const item = activity.value.find((entry) => entry.id === `report-${id}`)
  if (item) reveal(item)
}
</script>

<template>
  <div class="device-view">
    <header class="device-header">
      <a class="action-link" href="#/clients">← All Devices</a>
      <h2 id="device-heading" tabindex="-1">{{ device.hostname }}</h2>
      <p class="device-meta">
        <span>{{ device.os_version || device.os || 'Unknown OS' }}</span>
        <strong>{{ HEALTH_LABEL[status.health] }}</strong>
        <span :title="fullTime(device.last_seen)">Last Client Contact · {{ device.last_seen ? timeAgo(device.last_seen) : 'Never' }}</span>
        <span v-if="pending">{{ pending }} awaiting review</span>
      </p>
    </header>

    <nav class="section-nav" aria-label="Device Views">
      <button type="button" :aria-pressed="section === 'activity'" @click="section = 'activity'">Activity</button>
      <button type="button" :aria-pressed="section === 'settings'" @click="section = 'settings'">Client Settings</button>
    </nav>

    <ClientPanel v-if="section === 'settings'" :client="device" />

    <div v-else class="workspace" :class="{ 'workspace--open': selected, 'workspace--comparison': selected?.kind === 'change' }">
      <section class="panel" aria-labelledby="activity-heading">
        <header class="panel-heading">
          <div>
            <h3 id="activity-heading" tabindex="-1">Device Activity</h3>
            <p v-if="historyError" class="activity-availability" role="alert">{{ historyError }}</p>
          </div>
          <span class="count">{{ filtered.length }} of {{ activity.length }}</span>
        </header>
        <div class="filters">
          <label>
            <span>Activity Type</span>
            <select v-model="kind">
              <option value="">All Activity</option>
              <option value="report">{{ ACTIVITY_LABEL.report }}</option>
              <option value="change">{{ ACTIVITY_LABEL.change }}</option>
              <option value="fix">{{ ACTIVITY_LABEL.fix }}</option>
            </select>
          </label>
          <label>
            <span>Time Window</span>
            <select v-model.number="windowDays">
              <option :value="1">Last 24 Hours</option>
              <option :value="7">Last 7 Days</option>
              <option :value="0">All Time</option>
            </select>
          </label>
          <label v-if="queryNames.length">
            <span>Query</span>
            <select v-model="queryFilter">
              <option value="">All Queries</option>
              <option v-for="name in queryNames" :key="name" :value="name">{{ name }}</option>
            </select>
          </label>
          <input v-model="search" class="table-search" type="search" placeholder="Search activity…" aria-label="Search Activity" />
        </div>

        <details class="activity-guide">
          <summary>What Do These Events Mean?</summary>
          <dl>
            <dt>Last Client Contact</dt>
            <dd>The most recent time Boombox heard from the client, such as a request for work or a report submission.</dd>
            <dt>Query Report</dt>
            <dd>The client sent the results of its monitoring queries. A report can include query errors.</dd>
            <dt>Observed Change</dt>
            <dd>Boombox found a difference between two query reports from this device.</dd>
            <dt>Fix Event</dt>
            <dd>A fix was proposed or reviewed, a script was sent, or the client reported how the script ran.</dd>
          </dl>
        </details>

        <p v-if="!filtered.length" class="empty">
          {{ historyLoading ? 'Loading query history…' : activity.length ? 'No activity matches these filters.' : 'No activity is available for this device.' }}
        </p>
        <div v-else class="record-list">
          <table class="activity-table">
            <thead>
              <tr>
                <th v-for="column in activityColumns" :key="column.key" scope="col" :aria-sort="activitySort.directionFor(column.key)">
                  <SortButton :label="column.label" :direction="activitySort.directionFor(column.key)" @sort="activitySort.change(column.key, column.key === 'time' ? 'descending' : 'ascending')" />
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in filtered" :key="item.id" class="activity-row">
                <td class="timestamp">
                  <time :datetime="item.at" :title="fullTime(item.at)">
                    <span>{{ fullTime(item.at).slice(0, 10) }}</span>
                    <span>{{ fullTime(item.at).slice(11, 16) }}</span>
                  </time>
                </td>
                <td class="event-column">
                  <button :id="`activity-${item.id}`" type="button" class="table-row-action event-name"
                    :data-tone="item.kind === 'fix' ? item.tone : undefined"
                    :aria-label="`${item.event} · ${item.title}`"
                    :aria-controls="selected?.id === item.id ? detailId : undefined"
                    :aria-pressed="selected?.id === item.id" @click="select(item.id)">{{ item.event }}</button>
                </td>
                <td>
                  <span>{{ item.title }}</span>
                  <small v-if="item.detail && item.kind !== 'fix'" :class="item.tone">{{ item.detail }}</small>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="history.next_before !== null" class="history-actions">
          <button type="button" class="panel-close" :disabled="historyLoading" @click="loadHistory(true)">Load Older Reports</button>
        </div>
      </section>

      <section v-if="selected" :id="detailId" class="panel detail-panel" aria-labelledby="activity-detail-heading">
        <header class="panel-heading">
          <div>
            <p class="detail-type" :class="selected.kind === 'fix' ? selected.tone : undefined">{{ selected.event }}</p>
            <h3 id="activity-detail-heading" ref="detailHeading" tabindex="-1">{{ selected.title }}</h3>
            <time :datetime="selected.at">{{ fullTime(selected.at) }}</time>
          </div>
          <button type="button" class="panel-close" @click="closeDetails">Close Details</button>
        </header>

        <p v-if="detailError" class="result danger" role="alert">{{ detailError }}</p>
        <p v-else-if="selected.kind === 'report' && !selectedReport" class="result" role="status">Loading query report…</p>
        <template v-else-if="selected.kind === 'report' && selectedReport">
          <section class="query-list" aria-labelledby="report-queries-heading">
            <h4 id="report-queries-heading">Queries in This Report <span class="count">({{ selectedReport.results.length }})</span></h4>
            <button
              v-for="(entry, index) in selectedReport.results"
              :key="entry.name"
              type="button"
              :aria-pressed="selectedQueryIndex === index"
              aria-controls="report-query-results"
              @click="selectedQueryIndex = index"
            >
              <code>{{ entry.name }}</code>
              <span :class="{ danger: entry.error }">{{ entry.error ? 'Query Failed' : `${(entry.rows?.length ?? 0)} ${(entry.rows?.length ?? 0) === 1 ? 'row' : 'rows'}` }}</span>
            </button>
          </section>
          <section v-if="query" id="report-query-results" class="result" aria-labelledby="report-results-heading">
            <div class="result-heading">
              <h4 id="report-results-heading">Query Results</h4>
              <span class="count"> <code>{{ query.name }}</code> </span>
            </div>
            <p v-if="query.error" class="danger">Query failed: {{ query.error }}</p>
            <p v-else-if="!query.rows?.length">This query completed and returned zero rows.</p>
            <template v-else>
              <input v-if="(query.rows?.length ?? 0) > 1" v-model="resultSearch" class="table-search" type="search" placeholder="Filter result rows…" aria-label="Filter Query Results" />
              <div class="table-scroll result-table" tabindex="0" role="region" aria-label="Query Results">
                <table>
                  <thead>
                    <tr>
                      <th v-for="column in columns" :key="column" scope="col" :aria-sort="resultSort.directionFor(column)">
                        <SortButton v-if="(query.rows?.length ?? 0) > 1" :label="column" :direction="resultSort.directionFor(column)" @sort="resultSort.change(column)" />
                        <code v-else>{{ column }}</code>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(row, index) in queryRows" :key="index"><td v-for="column in columns" :key="column">{{ cellText(row[column]) }}</td></tr>
                    <tr v-if="!queryRows.length"><td :colspan="columns.length">No rows match your search.</td></tr>
                  </tbody>
                </table>
              </div>
            </template>
          </section>
          <p class="triage-status"><strong>AI Analysis</strong> <span>{{ analysisLabels[selected.report.triage_status] }}</span></p>
          <details class="report-json">
            <summary>Raw Report Data (JSON)</summary>
            <pre>{{ JSON.stringify({ results: selectedReport.results }, null, 2) }}</pre>
          </details>
        </template>

        <template v-else-if="selected.kind === 'change'">
          <div class="result">
            <h4>What Changed</h4>
            <p>Source query <code>{{ selected.change.query_name }}</code></p>
            <div id="query-comparison-table" class="table-scroll result-table comparison" tabindex="0" role="region" aria-label="Previous and New Query Results">
              <table>
                <thead>
                  <tr>
                    <th scope="col" class="comparison-status">Change</th>
                    <th v-for="side in comparedReports" :key="side.key" scope="col">
                      <span class="comparison-heading">
                        <strong>{{ side.label }}</strong>
                        <button v-if="side.report" type="button" class="panel-close source-link" @click="openReport(side.id)">
                          Report #{{ side.id }}
                        </button>
                        <time v-if="side.report" :datetime="side.report.received_at">{{ fullTime(side.report.received_at) }}</time>
                      </span>
                    </th>
                  </tr>
                </thead>
                <tbody v-if="visibleComparisonRows?.length">
                  <tr v-for="(row, index) in visibleComparisonRows" :key="index" :class="{ 'changed-row': row.label !== 'Unchanged' }">
                    <th scope="row">{{ row.label }}</th>
                    <td v-for="side in (['previous', 'current'] as const)" :key="side">
                      <dl v-if="row[side]" class="comparison-fields">
                        <div v-for="(value, field) in row[side]" :key="field">
                          <dt>{{ field }}</dt>
                          <dd><code>{{ cellText(value) }}</code></dd>
                        </div>
                      </dl>
                      <span v-else class="comparison-empty">No matching row.</span>
                    </td>
                  </tr>
                </tbody>
                <tbody v-else>
                  <tr>
                    <td colspan="3">{{ comparisonRows ? (unchangedCount ? 'No rows changed.' : 'Both reports returned zero rows.') : comparedReports.some(side => !side.report) ? 'Loading both reports…' : 'This comparison needs successful query results from both reports.' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-if="unchangedCount" class="comparison-actions">
              <button type="button" class="panel-close" aria-controls="query-comparison-table"
                :aria-expanded="showUnchanged" @click="showUnchanged = !showUnchanged">
                {{ showUnchanged ? 'Hide Unchanged Rows' : `Show ${unchangedCount} Unchanged ${unchangedCount === 1 ? 'Row' : 'Rows'}` }}
              </button>
            </div>
          </div>
        </template>

        <div v-else-if="selected.kind === 'fix'" class="result fix-detail">
          <p>{{ selected.detail }}</p>
          <section v-if="selected.fix.summary">
            <h4>Proposed Fix</h4>
            <p>{{ selected.fix.summary }}</p>
          </section>
          <RemediationExecution v-if="isApproved(selected.fix)" :key="selected.fix.id" :item="selected.fix" label="Latest Script Run" />
          <a class="action-link" :href="`#/${selected.fix.status === 'pending_review' ? 'review' : 'backlog'}?fix=${selected.fix.id}`">
            {{ selected.fix.status === 'pending_review' ? 'Open Fix for Review' : 'Open Fix History' }}
          </a>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.device-view { display: grid; gap: 14px; }
.device-header h2 { font-size: 1.55rem; margin: 5px 0; overflow-wrap: anywhere; }
.device-meta { display: flex; flex-wrap: wrap; gap: 4px 16px; align-items: baseline; }
.section-nav { display: flex; flex-wrap: wrap; gap: 4px; }
.section-nav { border-bottom: 1px solid var(--border); }
.section-nav button {
  background: transparent;
  border: 0;
  color: var(--muted);
  cursor: pointer;
  font: inherit;
  font-size: .85rem;
  padding: 8px 12px;
}
.section-nav button { border-bottom: 2px solid transparent; }
.section-nav button[aria-pressed="true"] { color: var(--text); border-bottom-color: var(--accent); }
.workspace--open { display: grid; grid-template-columns: minmax(0, 1.12fr) minmax(0, 1fr); gap: 14px; align-items: start; }
.panel { min-width: 0; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }
.panel-heading { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; padding: 14px 16px; border-bottom: 1px solid var(--border); }
h3, h4, p { margin: 0; overflow-wrap: anywhere; }
h3 { font-size: 1rem; }
h4 { font-size: .86rem; margin-bottom: 8px; }
p, small, .count { color: var(--muted); font-size: .8rem; }
.activity-availability { margin-top: 4px; }
.filters { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; padding: 10px 16px; border-bottom: 1px solid var(--border); }
.filters label { display: grid; gap: 4px; min-width: 0; color: var(--muted); font-size: .75rem; }
select { max-width: 100%; padding: 5px 7px; background: var(--bg); color: var(--text); border: 1px solid var(--border); border-radius: 5px; font: inherit; }
.activity-guide { padding: 8px 16px; border-bottom: 1px solid var(--border); }
.activity-guide summary { color: var(--accent); }
.activity-guide dl { display: grid; gap: 4px 12px; grid-template-columns: minmax(0, max-content) minmax(0, 1fr); margin: 8px 0 4px; font-size: .8rem; }
.activity-guide dt { font-weight: 600; }
.activity-guide dd { margin: 0; color: var(--muted); }
.record-list { max-height: 34rem; overflow: auto; }
.empty { padding: 12px 16px; }
.query-list { border-bottom: 1px solid var(--border); }
time { font-family: var(--mono); font-size: .75rem; color: var(--muted); }
.warning { color: var(--status-pending); }
.danger { color: var(--status-denied); }
.success { color: var(--status-approved); }
table { width: 100%; border-collapse: collapse; font-size: .82rem; }
th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
th { color: var(--muted); font-size: .73rem; background: var(--code-bg); }
tr:last-child > td, tr:last-child > th[scope="row"] { border-bottom: 0; }
.activity-row { position: relative; }
.activity-row:hover { background: color-mix(in srgb, var(--accent) 7%, var(--surface)); }
.activity-row:has([aria-pressed="true"]) { background: color-mix(in srgb, var(--accent) 13%, var(--surface)); }
.activity-row small { display: block; }
.timestamp { width: 7.25rem; }
.event-column { width: 12rem; }
.event-name { font-weight: 600; overflow-wrap: anywhere; }
.event-name[data-tone="success"] { color: var(--status-approved); }
.event-name[data-tone="danger"] { color: var(--status-denied); }
.timestamp span { display: block; }
.detail-panel .panel-heading { align-items: start; }
.detail-panel h3 { font-size: 1.12rem; margin-block: 4px; }
.detail-type { font-weight: 650; }
.result .table-search { margin-bottom: 8px; }
.query-list { display: grid; gap: 3px; padding: 12px 16px; }
.query-list h4, .result-heading h4 { margin: 0; }
.query-list h4 { margin-bottom: 5px; }
.result-heading { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin-bottom: 8px; }
.result-heading code { overflow-wrap: anywhere; }
.triage-status { padding: 0 16px 10px; }
.triage-status strong { color: var(--text); margin-right: 6px; }
.query-list button { display: flex; justify-content: space-between; gap: 8px; background: transparent; color: var(--text); padding: 5px 7px; border: 0; font: inherit; font-size: .8rem; cursor: pointer; text-align: left; }
.query-list button[aria-pressed="true"], .query-list button:hover { background: var(--code-bg); }
.query-list button[aria-pressed="true"] { box-shadow: inset 2px 0 var(--accent); }
.query-list code { overflow-wrap: anywhere; }
.query-list span { white-space: nowrap; }
.result { padding: 14px 16px; }
.result-table { border: 1px solid var(--border); border-radius: 4px; }
.result-table td { font-family: var(--mono); font-size: .77rem; }
.report-json { margin: 0 16px 14px; padding-top: 9px; border-top: 1px solid var(--border); }
summary { cursor: pointer; font-size: .82rem; }
pre { max-height: 18rem; overflow: auto; padding: 9px; background: var(--code-bg); color: var(--code-text); }
.workspace--comparison { display: block; }
.workspace--comparison > :first-child { display: none; }
.comparison { margin-top: 10px; }
.comparison-actions { margin-top: 10px; }
.comparison-actions .panel-close { margin-left: 0; }
.comparison table { table-layout: fixed; min-width: 22rem; }
.comparison th, .comparison td { vertical-align: top; }
.comparison-status { width: 23%; }
.comparison-heading { display: grid; justify-items: start; gap: 4px; }
.comparison-heading strong { color: var(--text); }
.comparison-fields { display: grid; gap: 7px; margin: 0; }
.comparison-fields dt { color: var(--muted); font: .72rem var(--sans, system-ui); }
.comparison-fields dd { margin: 0; }
.comparison-empty { color: var(--muted); font-family: system-ui, sans-serif; }
.source-link { margin: 0; color: var(--accent); }
.changed-row { background: color-mix(in srgb, var(--accent) 10%, var(--surface)); }
.changed-row th { background: transparent; color: var(--accent); }
.history-actions { border-top: 1px solid var(--border); padding: 8px 16px; }
.fix-detail { display: grid; justify-items: stretch; gap: 12px; }
@media (max-width: 880px) { .workspace--open { display: block; } .workspace--open > :first-child { display: none; } }
@media (max-width: 520px) {
  .activity-table th, .activity-table td { padding-inline: 6px; }
  .timestamp { width: auto; }
  .event-column { width: 32%; }
  .activity-guide dl { grid-template-columns: 1fr; }
  .activity-guide dd + dt { margin-top: 3px; }
}
</style>
