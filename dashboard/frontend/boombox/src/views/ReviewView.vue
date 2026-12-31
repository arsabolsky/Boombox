<script setup lang="ts">
import { computed, watch } from 'vue'
import { approve, changeAutoApprove, deny, refreshRemediation, saveScript, SEVERITY_RANK, store } from '../store'
import SettingSwitch from '../components/SettingSwitch.vue'
import RemediationList from '../components/RemediationList.vue'
import RemediationDetail from '../components/RemediationDetail.vue'
import { openLinkedFix, useInspector } from '../useInspector'

const autoApproveHint = computed(() => {
  if (store.autoApproveSaving) return 'Saving the setting…'
  if (store.loading) return 'Loading the setting…'
  if (store.autoApprove === null) return 'The current setting could not be loaded.'
  return store.autoApprove
    ? 'Eligible scripts are queued automatically after the server checks them.'
    : 'Scripts wait for your approval.'
})


const panelId = 'review-detail'
const { selectedId, select, close } = useInspector<number>(panelId)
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
openLinkedFix(() => pending.value.map((fix) => fix.id), select)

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
</script>

<template>
  <div class="grid">
    <section :id="`${panelId}-list`" tabindex="-1" class="left" aria-label="Fixes Awaiting Review">
      <SettingSwitch
        id="ai-auto-approval"
        label="AI Auto-Approval"
        class="auto"
        :hint="autoApproveHint"
        :checked="store.autoApprove === true"
        :busy="store.autoApproveSaving"
        :disabled="store.loading || store.discordSaving || store.autoApprove === null"
        @change="changeAutoApprove"
      />

      <div class="section-head">
        <h2>Awaiting Review</h2>
        <span class="count">{{ pending.length }}</span>
      </div>

      <p v-if="store.loading" class="loading">Loading alerts…</p>
      <div v-else-if="pending.length === 0" class="empty">
        <strong>Queue is clear.</strong>
        <span>Every proposed fix has been reviewed. Past decisions are in Fix History.</span>
      </div>
      <RemediationList
        v-else
        :items="pending"
        :selected-id="selectedId"
        :controls="panelId"
        @select="(item, event) => select(item.id, event)"
      />
    </section>

    <section class="right">
      <RemediationDetail
        :id="panelId"
        :item="selected"
        :busy="store.busy"
        @close="close"
        @approve="onApprove"
        @deny="onDeny"
        :save-draft="saveScript"
      />
    </section>
  </div>
</template>

<style scoped>
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 420px;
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
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 16px;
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
@media (max-width: 1180px) {
  .grid {
    grid-template-columns: 1fr;
  }
}
</style>
