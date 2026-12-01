<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { approve, changeAutoApprove, deny, refreshRemediation, saveScript, SEVERITY_RANK, store } from '../store'
import SummaryCards from '../components/SummaryCards.vue'
import RemediationList from '../components/RemediationList.vue'
import RemediationDetail from '../components/RemediationDetail.vue'

const selectedId = ref<number | null>(null)
// Opening a fix re-reads it, so it shows its current status (someone else may have reviewed it).
watch(selectedId, (id) => id !== null && refreshRemediation(id))

// Pending fixes, worst severity first, then newest.
const pending = computed(() =>
  store.items
    .filter((r) => r.status === 'pending_review')
    .sort((a, b) => {
      const s = (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9)
      if (s !== 0) return s
      return (b.created_at ?? '').localeCompare(a.created_at ?? '')
    }),
)

// Keep the just-reviewed item visible in the detail panel (showing its new
// status) even though it has dropped out of the pending list.
const selected = computed(
  () => store.items.find((r) => r.id === selectedId.value) ?? null,
)

async function onApprove({ id, script }: { id: number; script: string }) {
  // Persist any inline edit to the script before approving so the deployed fix
  // matches what the analyst sees.
  const current = store.items.find((r) => r.id === id)
  if (current && script !== (current.proposed_script ?? '')) {
    const ok = await saveScript(id, script)
    if (!ok) return
  }
  await approve(id)
}
async function onDeny(id: number) {
  await deny(id)
}
async function onSave({ id, script }: { id: number; script: string }) {
  await saveScript(id, script)
}
</script>

<template>
  <div class="grid">
    <section class="left">
      <SummaryCards :items="store.items" />

      <label class="auto" :class="{ 'auto--on': store.autoApprove }">
        <input
          type="checkbox"
          :checked="store.autoApprove"
          :disabled="store.usingMock"
          @change="changeAutoApprove(($event.target as HTMLInputElement).checked)"
        />
        <span>
          <strong>Auto-approve with the LLM judge</strong>
          <span class="auto__hint">
            {{ store.autoApprove
              ? 'On: a new AI fix the judge approves (and that passed the automatic checks) runs without waiting for you. Everything else still waits here.'
              : 'Off: every fix waits for you. The judge still gives its opinion on each one.' }}
          </span>
        </span>
      </label>

      <div class="section-head">
        <h2>Awaiting review</h2>
        <span class="count">{{ pending.length }}</span>
        <span class="hint">Sorted by severity, then newest</span>
      </div>

      <p v-if="store.loading" class="loading">Loading alerts…</p>
      <div v-else-if="pending.length === 0" class="empty">
        <strong>Queue is clear.</strong>
        <span>Every proposed fix has been reviewed. Past decisions are in the Backlog.</span>
      </div>
      <RemediationList
        v-else
        :items="pending"
        :selected-id="selectedId"
        @select="(item) => (selectedId = item.id)"
      />
    </section>

    <section class="right">
      <RemediationDetail
        :item="selected"
        :busy="store.busy"
        @close="selectedId = null"
        @approve="onApprove"
        @deny="onDeny"
        @save="onSave"
      />
    </section>
  </div>
</template>

<style scoped>
.grid {
  display: grid;
  grid-template-columns: 1fr 420px;
  gap: 20px;
  align-items: start;
}
.left,
.right {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.auto {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 16px;
  cursor: pointer;
  font-size: 0.85rem;
}
.auto input {
  margin-top: 3px;
  accent-color: var(--accent);
}
.auto--on {
  border-color: var(--accent);
  box-shadow: inset 0 0 0 1px var(--accent);
}
.auto span {
  display: flex;
  flex-direction: column;
}
.auto__hint {
  color: var(--muted);
  font-size: 0.78rem;
}
.section-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.section-head h2 {
  font-size: 1rem;
  margin: 0;
}
.count {
  font-size: 0.72rem;
  background: color-mix(in srgb, var(--status-pending) 18%, transparent);
  color: var(--status-pending);
  padding: 1px 8px;
  border-radius: 999px;
  font-weight: 600;
}
.hint {
  margin-left: auto;
  font-size: 0.75rem;
  color: var(--muted);
}
.loading {
  color: var(--muted);
  padding: 40px;
  text-align: center;
}
.empty {
  background: var(--surface);
  border: 1px dashed var(--border);
  border-radius: 12px;
  padding: 36px;
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: var(--muted);
  font-size: 0.88rem;
}
.empty strong {
  color: var(--text);
}
@media (max-width: 980px) {
  .grid {
    grid-template-columns: 1fr;
  }
}
</style>
