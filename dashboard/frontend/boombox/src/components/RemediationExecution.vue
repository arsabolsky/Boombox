<script setup lang="ts">
import { computed, reactive } from 'vue'
import type { Remediation } from '../types'
import { EXECUTION_LABEL, executionState, type ExecutionState } from '../execution'

const props = withDefaults(defineProps<{ item: Remediation; label?: string }>(), { label: 'Script Run' })

const state = computed(() => executionState(props.item))
const streams = ['stdout', 'stderr'] as const
const openStreams = reactive({ stdout: false, stderr: false })

function setStreamOpen(stream: (typeof streams)[number], event: Event) {
  if (event.currentTarget instanceof HTMLDetailsElement) {
    openStreams[stream] = event.currentTarget.open
  }
}

const hasReport = computed(() => state.value === 'succeeded' || state.value === 'failed')

const explanation: Record<ExecutionState, string> = {
  awaiting_delivery: 'The server is waiting for the endpoint to pick up the script.',
  delivered: 'The server handed off the script and is waiting for the endpoint to report an outcome.',
  succeeded: 'The endpoint reported success. Confirm the issue cleared using endpoint evidence.',
  failed: 'The endpoint reported a failed run. Inspect the script output for details.',
  legacy_delivery: 'The server handed off the script before execution reporting was available.',
  unavailable: 'Execution tracking is unavailable for this record.',
  not_scheduled: 'This remediation has not been queued.',
}

function utcTime(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toISOString().slice(0, 19).replace('T', ' ') + ' UTC'
}
</script>

<template>
  <section class="execution" :aria-label="label">
    <header class="execution__head">
      <h3>{{ label }}</h3>
      <strong :data-state="state">{{ EXECUTION_LABEL[state] }}</strong>
    </header>
    <p class="execution__note">{{ explanation[state] }}</p>
    <dl v-if="item.delivered_at || hasReport" class="execution__facts">
      <div>
        <dt>Delivered</dt>
        <dd>{{ utcTime(item.delivered_at) }}</dd>
      </div>
      <div v-if="hasReport">
        <dt>Reported</dt>
        <dd>{{ utcTime(item.reported_at) }}</dd>
      </div>
      <div v-if="hasReport">
        <dt>Exit Code</dt>
        <dd>{{ item.exit_code ?? '—' }}</dd>
      </div>
    </dl>
    <div v-if="hasReport" class="execution__streams">
      <details v-for="stream in streams" :key="stream" @toggle="setStreamOpen(stream, $event)">
        <summary>
          <span>{{ stream === 'stdout' ? 'Standard Output (stdout)' : 'Standard Error (stderr)' }}</span>
          <span v-if="item[stream] === ''" class="execution__stream-state">Empty</span>
          <span v-else-if="item[stream] == null" class="execution__stream-state">Unavailable</span>
        </summary>
        <template v-if="openStreams[stream]">
          <pre v-if="item[stream]"><code>{{ item[stream] }}</code></pre>
          <p v-else class="execution__note">{{ item[stream] === '' ? 'The endpoint returned an empty stream.' : 'The report did not include this stream.' }}</p>
        </template>
      </details>
    </div>
  </section>
</template>

<style scoped>
.execution {
  min-width: 0;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 13px;
}
.execution__head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 12px;
  align-items: baseline;
}
.execution__head h3 {
  font-size: 0.88rem;
  margin: 0;
}
.execution__head strong {
  font-size: 0.8rem;
  color: var(--muted);
}
.execution__head [data-state='failed'] { color: var(--status-denied); }
.execution__head [data-state='succeeded'] { color: var(--status-approved); }
.execution__head [data-state='delivered'] { color: var(--status-pending); }
.execution__note {
  color: var(--muted);
  font-size: 0.8rem;
  margin: 5px 0 0;
}
.execution__facts {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px 12px;
  margin: 12px 0 0;
}
.execution__facts dt,
.execution__stream-state {
  color: var(--muted);
  font-size: 0.72rem;
}
.execution__facts dd {
  margin: 1px 0 0;
  font: 0.72rem/1.5 var(--mono);
  overflow-wrap: anywhere;
}
.execution__streams {
  display: grid;
  gap: 6px;
  margin-top: 12px;
}
.execution__streams details {
  background: var(--code-bg);
  border: 1px solid var(--border);
  border-radius: 5px;
  padding: 6px 8px;
}
.execution__streams summary {
  cursor: pointer;
  font: 0.77rem/1.5 var(--mono);
}
.execution__streams summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.execution__stream-state {
  float: right;
}
.execution__streams pre {
  overflow: auto;
  max-height: 14rem;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--code-text);
  font: 0.75rem/1.5 var(--mono);
  margin: 7px 0 1px;
}
.execution__streams code {
  font: inherit;
}
</style>
