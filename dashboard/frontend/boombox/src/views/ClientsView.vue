<script setup lang="ts">
import SortButton from '../components/SortButton.vue'
import { matchesSearch, sortTime, useTableSort } from '../tableSort'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { store } from '../store'
import { fullTime, timeAgo } from '../time'
import { assess, HEALTH_LABEL, HEALTH_ORDER, OFFLINE_AFTER_MS, STALE_AFTER_MS, type Health } from '../health'
import SelectionRow from '../components/SelectionRow.vue'
import DeviceView from './DeviceView.vue'
import type { Endpoint } from '../types'

const props = defineProps<{ deviceHost: string | null; linkedFix: number | null }>()

const filter = ref<Health | 'all'>('all')
const typeFilter = ref<'all' | 'linux' | 'windows'>('all')
const query = ref('')
const columns = [
  { key: 'health', label: 'Device Status' },
  { key: 'hostname', label: 'Device' },
  { key: 'reason', label: 'Reason' },
  { key: 'pending', label: 'Pending Review' },
  { key: 'seen', label: 'Last Client Contact' },
  { key: 'events_24h', label: 'Events (24h)' },
] as const
const deviceSort = useTableSort<(typeof columns)[number]['key']>('health')
const selectedId = ref<string>()
watch(() => props.deviceHost, (hostname) => {
  if (!hostname) selectedId.value = undefined
})
let openedFrom: HTMLElement | null = null
const matches = computed(() => store.endpoints.filter((device) => device.hostname === props.deviceHost))
const selected = computed(() =>
  matches.value.find((device) => device.client_id === selectedId.value)
    ?? (matches.value.length === 1 ? matches.value[0] : undefined),
)

function openDevice(device: Endpoint, event: MouseEvent) {
  selectedId.value = device.client_id
  openedFrom = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  window.location.hash = `/clients?device=${encodeURIComponent(device.hostname)}`
}

watch(() => selected.value?.client_id, async (id) => {
  await nextTick()
  if (id && !props.linkedFix) document.getElementById('device-heading')?.focus()
  if (!id && !props.deviceHost) {
    if (openedFrom?.isConnected) openedFrom.focus()
    else document.getElementById('device-inventory')?.focus()
  }
}, { immediate: true })

// Re-evaluate "last seen" based health every 30s even without a reload.
const now = ref(Date.now())
let timer: number | undefined
onMounted(() => (timer = window.setInterval(() => (now.value = Date.now()), 30_000)))
onBeforeUnmount(() => window.clearInterval(timer))

const assessed = computed(() =>
  store.endpoints
    .map((e) => ({ ...e, ...assess(e, now.value) }))
    .sort(
      (a, b) =>
        HEALTH_ORDER.indexOf(a.health) - HEALTH_ORDER.indexOf(b.health) ||
        a.hostname.localeCompare(b.hostname),
    ),
)

const counts = computed(() => {
  const c = { all: assessed.value.length } as Record<Health | 'all', number>
  for (const h of HEALTH_ORDER) c[h] = assessed.value.filter((e) => e.health === h).length
  return c
})

const rows = computed(() => {
  const choosingDevice = props.deviceHost && matches.value.length > 1 && !selected.value
  const matching = choosingDevice
    ? assessed.value.filter((device) => device.hostname === props.deviceHost)
    : assessed.value
      .filter((e) => filter.value === 'all' || e.health === filter.value)
      .filter((e) => typeFilter.value === 'all' || e.os_type === typeFilter.value)
      .filter((e) => matchesSearch(query.value, e.hostname, e.os, e.os_version, ...e.reasons))
  return deviceSort.sort(matching, (device, column) => {
    if (column === 'health') return HEALTH_ORDER.indexOf(device.health)
    if (column === 'reason') return device.reasons[0]
    if (column === 'pending') return device.pending_critical + device.pending_high + device.pending_medium + device.pending_low
    if (column === 'seen') return sortTime(device.last_seen)
    return device[column]
  })
})

const ICON: Record<Health, string> = { at_risk: '✕', offline: '○', degraded: '▲', healthy: '●', disabled: '⏸' }
const SEVS = ['critical', 'high', 'medium', 'low'] as const
const mins = (ms: number) => Math.round(ms / 60_000)
const typeCounts = computed(() => ({
  linux: store.endpoints.filter((e) => e.os_type === 'linux').length,
  windows: store.endpoints.filter((e) => e.os_type === 'windows').length,
}))
</script>

<template>
  <DeviceView v-if="selected" :key="selected.client_id" :device="selected" :linked-fix="linkedFix" />
  <section v-show="!selected" id="device-inventory" tabindex="-1" class="clients" aria-label="Device Inventory">
    <p v-if="deviceHost && !store.loading" class="scope-message">
      {{ matches.length > 1 ? 'More than one device uses this hostname. Choose a device below.' : 'This device could not be found.' }}
      <a class="action-link" href="#/clients">All Devices</a>
    </p>
    <div class="summary" role="group" aria-label="Device Health">
      <button
        type="button"
        class="chip chip--all"
        :aria-pressed="filter === 'all'"
        :class="{ 'chip--active': filter === 'all' }"
        @click="filter = 'all'"
      >
        <span class="chip__value">{{ counts.all }}</span>
        <span class="chip__label">All Devices</span>
      </button>
      <button
        v-for="h in HEALTH_ORDER"
        :key="h"
        type="button"
        class="chip"
        :aria-pressed="filter === h"
        :class="[`h--${h}`, { 'chip--active': filter === h }]"
        @click="filter = h"
      >
        <span class="chip__value">{{ counts[h] }}</span>
        <span class="chip__label"><span aria-hidden="true">{{ ICON[h] }}</span> {{ HEALTH_LABEL[h] }}</span>
      </button>
    </div>

    <div class="toolbar">
      <input
        v-model="query"
        class="control"
        type="search"
        placeholder="Search device, OS, or reason…"
        aria-label="Search Devices"
      />
      <select v-model="typeFilter" class="control control--select" aria-label="Operating System">
        <option value="all">All Types</option>
        <option value="linux">Linux ({{ typeCounts.linux }})</option>
        <option value="windows">Windows ({{ typeCounts.windows }})</option>
      </select>
      <span class="muted">
        Degraded after {{ mins(STALE_AFTER_MS) }} min without client contact, offline after
        {{ mins(OFFLINE_AFTER_MS) }} min. High or critical alerts awaiting review mark a device as At Risk.
      </span>
    </div>

    <p v-if="store.loading && !store.endpoints.length" class="empty">Loading devices…</p>

    <div v-else class="table">
      <div class="table__head">
          <SortButton v-for="column in columns" :key="column.key" :label="column.label"
            :direction="deviceSort.directionFor(column.key)" @sort="deviceSort.change(column.key, ['pending', 'seen', 'events_24h'].includes(column.key) ? 'descending' : 'ascending')" />
        </div>

      <p v-if="rows.length === 0" class="empty">
        {{ store.endpoints.length ? 'No devices match these filters.' : 'No devices have registered yet.' }}
      </p>

      <SelectionRow
        v-for="e in rows"
        :key="e.client_id"
        class="row"
        :class="`row--${e.health}`"
        :aria-label="`Open Device ${e.hostname}`"
        @select="openDevice(e, $event)"
      >
        <span>
          <span class="badge" :class="`h--${e.health}`">
            <span aria-hidden="true">{{ ICON[e.health] }}</span> {{ HEALTH_LABEL[e.health] }}
          </span>
        </span>
        <span class="host">
          <span class="host__name mono">{{ e.hostname }}</span>
          <span class="host__sub">{{ e.os_version || e.os || 'Unknown OS' }}</span>
        </span>
        <span class="col-why why">
          <span v-for="r in e.reasons" :key="r">{{ r }}</span>
        </span>
        <span class="alerts">
          <template v-for="s in SEVS" :key="s">
            <span v-if="e[`pending_${s}`]" class="pill" :class="`sev--${s}`" :title="`${s} pending review`">
              {{ e[`pending_${s}`] }} {{ s.charAt(0).toUpperCase() + s.slice(1) }}
            </span>
          </template>
          <span
            v-if="!e.pending_critical && !e.pending_high && !e.pending_medium && !e.pending_low"
            class="muted"
          >None</span>
        </span>
        <span class="col-seen muted" :title="fullTime(e.last_seen)">{{ e.last_seen ? timeAgo(e.last_seen) : 'Never' }}</span>
        <span class="col-ev num muted" :title="`${e.event_count} events total`">{{ e.events_24h }}</span>
      </SelectionRow>
    </div>
    <p class="footnote">
      Showing {{ rows.length }} of {{ assessed.length }} devices.
    </p>
  </section>
</template>

<style scoped>
.scope-message { color: var(--muted); margin: 0; }
.clients {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.chip--all { --h: var(--accent); }
.h--at_risk { --h: var(--sev-critical); }
.h--offline { --h: var(--muted); }
.h--degraded { --h: var(--sev-medium); }
.h--healthy { --h: var(--status-approved); }
.h--disabled { --h: var(--muted); }

.summary {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 12px;
}
.chip {
  min-width: 0;
  overflow-wrap: anywhere;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 16px;
  text-align: left;
  color: var(--text);
  font: inherit;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.chip:hover {
  border-color: color-mix(in srgb, var(--h) 50%, var(--border));
}
.chip--active {
  border-color: var(--h);
  box-shadow: inset 0 0 0 1px var(--h);
}
.chip__value {
  font-size: 1.7rem;
  font-weight: 700;
  line-height: 1.1;
}
.chip:not(.chip--all) .chip__value {
  color: var(--h);
}
.chip__label {
  font-size: 0.78rem;
  color: var(--muted);
  font-weight: 500;
}
.chip:not(.chip--all) .chip__label span {
  color: var(--h);
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}
.control {
  max-width: 100%;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text);
  font: inherit;
  font-size: 0.84rem;
  padding: 8px 10px;
  min-width: 220px;
}
.control:focus {
  border-color: var(--accent);
}
.muted {
  color: var(--muted);
  font-size: 0.78rem;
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
  grid-template-columns: 6rem minmax(110px, 1.1fr) minmax(105px, 1.2fr) minmax(85px, .65fr) minmax(64px, .45fr) minmax(68px, .45fr);
  column-gap: 12px;
  align-items: center;
  padding: 11px 18px;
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
.row--at_risk {
  box-shadow: inset 3px 0 0 var(--sev-critical);
}
.row--offline {
  box-shadow: inset 3px 0 0 var(--muted);
}
.row--disabled {
  opacity: 0.6;
}
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 10px;
  border-radius: 6px;
  font-size: 0.72rem;
  font-weight: 600;
  white-space: nowrap;
  color: var(--h);
  background: color-mix(in srgb, var(--h) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--h) 35%, transparent);
}
.control--select {
  min-width: 0;
}
.host {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.host__name {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.host__sub {
  overflow-wrap: anywhere;
  font-size: 0.74rem;
  color: var(--muted);
}
.why {
  display: flex;
  flex-direction: column;
  font-size: 0.8rem;
  color: var(--muted);
}
.alerts {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.pill {
  font-size: 0.7rem;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 999px;
  white-space: nowrap;
  color: var(--c);
  background: color-mix(in srgb, var(--c) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--c) 40%, transparent);
}
.sev--critical { --c: var(--sev-critical); }
.sev--high { --c: var(--sev-high); }
.sev--medium { --c: var(--sev-medium); }
.sev--low { --c: var(--sev-low); }
.mono {
  font-family: var(--mono);
}
.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--muted);
  margin: 0;
}
.footnote {
  margin: 0;
  font-size: 0.75rem;
  color: var(--muted);
}
@media (max-width: 900px) {
  .summary {
    grid-template-columns: repeat(3, 1fr);
  }
  .table__head {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
  }
  .row {
    grid-template-columns: auto minmax(0, 1fr);
  }
  .col-ev { grid-column: 2; }
  .col-ev::before { content: 'Events (24h): '; }
  .col-seen { grid-column: 2; }
  .col-seen::before { content: 'Last Client Contact: '; }
  .why,
  .alerts {
    grid-column: 1 / -1;
  }
}
@media (max-width: 460px) {
  .control[type="search"] { width: 100%; min-width: 0; }
  .summary {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
