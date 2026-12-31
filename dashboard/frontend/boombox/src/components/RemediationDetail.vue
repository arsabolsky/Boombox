<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Remediation } from '../types'
import { fullTime } from '../time'
import { store } from '../store'
import SeverityBadge from './SeverityBadge.vue'
import StatusBadge from './StatusBadge.vue'
import RemediationExecution from './RemediationExecution.vue'
import { isApproved } from '../status'

const props = defineProps<{
  item: Remediation | null
  busy: boolean
  emptyMessage?: string
  saveDraft?: (id: number, script: string) => Promise<boolean>
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'approve', payload: { id: number; script: string }): void
  (e: 'deny', id: number): void
}>()

const editing = ref(false)
const draftScript = ref('')

watch(
  () => [props.item?.id, props.item?.status, props.item?.proposed_script] as const,
  ([id, status, script], previous) => {
    if (id !== previous?.[0] || status !== 'pending_review') editing.value = false
    // Keep unsaved edits when this same remediation is refreshed.
    if (!editing.value) draftScript.value = script ?? ''
  },
  { immediate: true },
)

const dirty = computed(() => draftScript.value !== (props.item?.proposed_script ?? ''))

function toggleEdit() {
  editing.value = !editing.value
  if (!editing.value) {
    draftScript.value = props.item?.proposed_script ?? ''
  }
}

async function saveScript() {
  const id = props.item?.id
  if (id === undefined || !dirty.value || !props.saveDraft || props.busy) return
  const saved = await props.saveDraft(id, draftScript.value)
  if (saved && props.item?.id === id) editing.value = false
}

const copyState = ref<'idle' | 'copied' | 'failed'>('idle')
let copyTimer: number | undefined

/**
 * Copy the script shown in the pane. `navigator.clipboard` only exists in a
 * secure context (https or localhost), so when the dashboard is opened over
 * plain http on another host we fall back to a hidden textarea + execCommand.
 */
async function copyScript() {
  const text = draftScript.value
  let ok = false
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      ok = true
    } catch {
      ok = false
    }
  }
  if (!ok) {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    try {
      ok = document.execCommand('copy')
    } catch {
      ok = false
    }
    document.body.removeChild(ta)
  }
  copyState.value = ok ? 'copied' : 'failed'
  window.clearTimeout(copyTimer)
  copyTimer = window.setTimeout(() => (copyState.value = 'idle'), 1500)
}
</script>

<template>
  <aside tabindex="-1" aria-label="Remediation Details" class="detail" :class="{ 'detail--open': item }">
    <template v-if="item">
      <header class="detail__head">
        <div class="detail__head-top">
          <SeverityBadge :severity="item.severity" />
          <StatusBadge :status="item.status === 'executed' ? 'approved' : item.status" />
          <button type="button" class="panel-close" aria-label="Close Remediation Details" title="Close Details" @click="emit('close')">✕</button>
        </div>
        <h2 class="detail__title">{{ item.title }}</h2>
        <div class="detail__meta">
          <span>Remediation #{{ item.id }}</span>
          <span>·</span>
          <span>Event #{{ item.event_id }}</span>
          <span>·</span>
          <span>{{ fullTime(item.created_at) }}</span>
        </div>
      </header>

      <section v-if="item.hostname || item.client_id" class="section">
        <h3 class="section__label">Affected Device</h3>
        <div class="client">
          <span class="client__host">{{ item.hostname ?? 'Unknown Device' }}</span>
          <a class="action-link" v-if="item.hostname && store.endpoints.some((device) => device.client_id === item?.client_id)"
            :href="`#/clients?device=${encodeURIComponent(item.hostname)}&fix=${item.id}`"
          >
            View Device Activity
          </a>
        </div>
      </section>

      <RemediationExecution v-if="isApproved(item)" :key="item.id" :item="item" />

      <section class="section">
        <h3 class="section__label">Remediation Summary</h3>
        <p class="analysis">{{ item.summary || 'No summary provided.' }}</p>
      </section>

      <section class="section">
        <div class="section__row">
          <h3 class="section__label">{{ item.status === 'pending_review' ? 'Proposed Remediation Script' : 'Remediation Script' }}</h3>
          <div class="script-actions">
            <button class="link-btn" :disabled="!draftScript" @click="copyScript">
              {{ copyState === 'copied' ? 'Copied' : copyState === 'failed' ? 'Copy Failed' : 'Copy' }}
            </button>
            <span v-if="copyState !== 'idle'" class="copy-feedback" role="status">
              {{ copyState === 'copied' ? 'Script copied.' : 'The script could not be copied.' }}
            </span>
            <template v-if="item.status === 'pending_review' && saveDraft">
              <button
                v-if="editing"
                class="link-btn"
                :disabled="busy || !dirty"
                @click="saveScript"
              >
                Save
              </button>
              <button class="link-btn" :disabled="busy" @click="toggleEdit">
                {{ editing ? 'Cancel' : 'Modify' }}
              </button>
            </template>
          </div>
        </div>

        <textarea
          v-if="editing"
          v-model="draftScript"
          class="script-edit"
          spellcheck="false"
          aria-label="Remediation Script"
          :readonly="busy"
          rows="10"
        />
        <pre v-else class="script"><code>{{ draftScript || '# (no script proposed)' }}</code></pre>
        <p v-if="editing" class="edit-note">
          Save your changes, or approve to save them and queue the script for the next endpoint poll.
        </p>
      </section>

      <section v-if="item.status !== 'pending_review'" class="review-note">
        <StatusBadge :status="item.status === 'executed' ? 'approved' : item.status" />
        <span v-if="item.reviewed_by === 'llm-judge'">Approved automatically ·</span>
        {{ fullTime(item.reviewed_at) }}
      </section>

      <p v-if="item.status === 'pending_review' && !draftScript.trim()" class="edit-note">
        Add a script before approving this remediation.
      </p>

      <footer v-if="item.status === 'pending_review'" class="actions">
        <button class="btn btn--deny" :disabled="busy" @click="emit('deny', item.id)">
          Deny
        </button>
        <button
          class="btn btn--approve"
          :disabled="busy || !draftScript.trim()"
          @click="emit('approve', { id: item.id, script: draftScript })"
        >
          {{ busy ? 'Working…' : 'Approve & Queue' }}
        </button>
      </footer>
    </template>

    <div v-else class="placeholder">
      <div class="placeholder__icon">🛡️</div>
      <p>{{ emptyMessage ?? 'Select an alert to review the evidence and proposed fix.' }}</p>
    </div>
  </aside>
</template>

<style scoped>
.detail {
  min-width: 0;
  overflow-wrap: anywhere;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  position: sticky;
  top: 20px;
  max-height: calc(100vh - 40px);
  overflow-y: auto;
}
.detail__head-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.detail__title {
  font-size: 1.15rem;
  margin: 12px 0 6px;
  line-height: 1.3;
}
.detail__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 0.78rem;
  color: var(--muted);
  font-family: var(--mono);
}
.section__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.section__label {
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
  margin: 0 0 8px;
  font-weight: 600;
}
.analysis {
  margin: 0;
  font-size: 0.92rem;
  line-height: 1.55;
  color: var(--text);
}
.copy-feedback {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
.script-actions {
  display: flex;
  gap: 12px;
}
.link-btn {
  background: none;
  border: none;
  color: var(--accent);
  cursor: pointer;
  font: inherit;
  font-size: 0.8rem;
  padding: 0;
}
.link-btn:hover:not(:disabled) {
  text-decoration: underline;
}
.link-btn:disabled {
  opacity: 0.45;
  cursor: default;
}
.client {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.client__host {
  font-weight: 600;
  font-size: 0.95rem;
}
.mono {
  font-family: var(--mono);
}
.script,
.script-edit {
  background: var(--code-bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
  font-family: var(--mono);
  font-size: 0.82rem;
  line-height: 1.5;
  color: var(--code-text);
  overflow-x: auto;
  margin: 0;
}
.script-edit {
  width: 100%;
  resize: vertical;
  box-sizing: border-box;
}
.script-edit:focus {
  border-color: var(--accent);
}
.edit-note {
  font-size: 0.75rem;
  color: var(--status-pending);
  margin: 8px 0 0;
}
.review-note {
  font-size: 0.82rem;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.actions {
  display: flex;
  gap: 12px;
  margin-top: auto;
  padding-top: 8px;
}
.btn {
  flex: 1;
  padding: 11px 16px;
  border-radius: 8px;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: filter 0.12s ease;
}
.btn:disabled {
  opacity: 0.6;
  cursor: default;
}
.btn:not(:disabled):hover {
  filter: brightness(1.1);
}
.btn--approve {
  background: var(--status-approved);
  color: var(--on-approved);
}
.btn--deny {
  background: transparent;
  border-color: color-mix(in srgb, var(--status-denied) 55%, transparent);
  color: var(--status-denied);
}
.placeholder {
  text-align: center;
  color: var(--muted);
  padding: 60px 20px;
}
.placeholder__icon {
  font-size: 2.4rem;
  margin-bottom: 12px;
}
@media (max-width: 1180px) {
  .detail { position: static; max-height: none; overflow: visible; }
}
@media (max-width: 520px) {
  .detail { padding: 14px; }
}
</style>
