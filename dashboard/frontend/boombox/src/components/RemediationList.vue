<script setup lang="ts">
import SortButton from './SortButton.vue'
import { matchesSearch, sortTime, useTableSort } from '../tableSort'
import { computed, ref } from 'vue'
import { SEVERITY_RANK } from '../store'
import type { Remediation } from '../types'
import { timeAgo } from '../time'
import SeverityBadge from './SeverityBadge.vue'
import SelectionRow from './SelectionRow.vue'

const props = defineProps<{
  items: Remediation[]
  selectedId: number | null
  controls: string
}>()

defineEmits<{ (e: 'select', item: Remediation, event: MouseEvent): void }>()

const search = ref('')
const severity = ref('')
const severityLevels = ['Critical', 'High', 'Medium', 'Low']
const columns = [
  { key: 'severity', label: 'Severity' },
  { key: 'title', label: 'Alert' },
  { key: 'device', label: 'Device' },
  { key: 'created_at', label: 'Detected' },
] as const
const reviewSort = useTableSort<(typeof columns)[number]['key']>('severity')

function deviceName(item: Remediation) {
  return item.hostname ?? item.client_id?.slice(0, 8) ?? '—'
}

const rows = computed(() => reviewSort.sort(
  props.items.filter((item) =>
    (!severity.value || item.severity === severity.value) &&
    matchesSearch(search.value, item.title, item.summary, deviceName(item), item.id),
  ),
  (item, column) => {
    if (column === 'severity') return SEVERITY_RANK[item.severity]
    if (column === 'device') return deviceName(item)
    if (column === 'created_at') return sortTime(item.created_at)
    return item.title
  },
))
</script>

<template>
  <div class="list">
    <div class="list__filters">
      <input v-model="search" class="table-search" type="search" placeholder="Search alert, device, or ID…" aria-label="Search Alerts Awaiting Review" />
      <select v-model="severity" class="table-search" aria-label="Review Alert Severity">
        <option value="">All Severities</option>
        <option v-for="level in severityLevels" :key="level" :value="level.toLowerCase()">{{ level }}</option>
      </select>
    </div>
    <div class="list__head">
          <SortButton v-for="column in columns" :key="column.key" :label="column.label"
            :direction="reviewSort.directionFor(column.key)" @sort="reviewSort.change(column.key, column.key === 'created_at' ? 'descending' : 'ascending')" />
        </div>

    <p v-if="rows.length === 0" class="empty">No alerts match these filters.</p>

    <SelectionRow
      v-for="item in rows"
      :key="item.id"
      class="row"
      :selected="item.id === selectedId"
      :controls="controls"
      @select="$emit('select', item, $event)"
    >
      <span><SeverityBadge :severity="item.severity" /></span>
      <span class="title">
        <span class="title__text">{{ item.title }}</span>
      </span>
      <span class="col-client">
        <span class="client">{{ deviceName(item) }}</span>
      </span>
      <span class="col-time muted">{{ timeAgo(item.created_at) }}</span>
    </SelectionRow>
  </div>
</template>

<style scoped>
.list {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
}
.list__filters { display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 18px; }
.list__head,
.row {
  display: grid;
  grid-template-columns: 5.75rem minmax(0, 1fr) minmax(100px, .52fr) 62px;
  gap: 12px;
  align-items: center;
  padding: 12px 18px;
  text-align: left;
}
.list__head {
  font-size: 0.72rem;
  letter-spacing: 0.04em;
  color: var(--muted);
  border-bottom: 1px solid var(--border);
  background: color-mix(in srgb, var(--border) 25%, transparent);
}
.title {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.title__text {
  font-weight: 600;
  font-size: 0.9rem;
  overflow-wrap: anywhere;
}
.col-client {
  min-width: 0;
}
.client {
  font-size: 0.82rem;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  display: block;
}
.muted {
  color: var(--muted);
  font-size: 0.82rem;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--muted);
}
@media (max-width: 720px) {
  .list__head {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
  }
  .row {
    grid-template-columns: auto minmax(0, 1fr);
    grid-template-areas:
      'sev age'
      'title title'
      'device device';
    row-gap: 6px;
  }
  .row > :first-child { grid-area: sev; }
  .title { grid-area: title; }
  .col-client { grid-area: device; }
  .col-time { grid-area: age; justify-self: end; }
}
</style>
