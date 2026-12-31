<script setup lang="ts">
defineProps<{ label: string; direction?: 'ascending' | 'descending' }>()
defineEmits<{ sort: [] }>()
</script>

<template>
  <button
    type="button"
    class="sort-button"
    :aria-label="`Sort by ${label}${direction ? `, ${direction}` : ''}`"
    @click="$emit('sort')"
  >
    {{ label }} <span aria-hidden="true">{{ direction === 'ascending' ? '↑' : direction === 'descending' ? '↓' : '↕' }}</span>
  </button>
</template>

<style scoped>
.sort-button {
  padding: 3px 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: inherit;
  cursor: pointer;
}
.sort-button:hover { color: var(--accent); }
.sort-button span { color: var(--muted); }
</style>
