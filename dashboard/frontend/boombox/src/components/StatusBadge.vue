<script setup lang="ts">
const props = defineProps<{ status: string }>()
const LABELS: Record<string, string> = {
  pending_review: 'Pending Review',
  approved: 'Approved',
  denied: 'Denied',
  executed: 'Legacy Delivery',
}
const label = () => LABELS[props.status] ?? props.status
</script>

<template>
  <span class="status" :class="`status--${status.toLowerCase()}`">{{ label() }}</span>
</template>

<style scoped>
.status {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 6px;
  font-size: 0.72rem;
  font-weight: 600;
  border: 1px solid var(--border);
  white-space: nowrap;
}
.status--pending_review {
  color: var(--status-pending);
  background: color-mix(in srgb, var(--status-pending) 12%, transparent);
  border-color: color-mix(in srgb, var(--status-pending) 35%, transparent);
}
.status--approved {
  color: var(--status-approved);
  background: color-mix(in srgb, var(--status-approved) 12%, transparent);
  border-color: color-mix(in srgb, var(--status-approved) 35%, transparent);
}
/* Older clients have a recorded handoff and no reported outcome. */
.status--executed {
  color: var(--muted);
  background: var(--code-bg);
  border-color: var(--border);
}
.status--denied {
  color: var(--status-denied);
  background: color-mix(in srgb, var(--status-denied) 12%, transparent);
  border-color: color-mix(in srgb, var(--status-denied) 35%, transparent);
}
</style>
