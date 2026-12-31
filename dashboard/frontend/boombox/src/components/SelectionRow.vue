<script setup lang="ts">
defineProps<{ selected?: boolean; controls?: string }>()
defineEmits<{ select: [event: MouseEvent] }>()
</script>

<template>
  <button
    type="button"
    class="selection-row"
    :aria-pressed="selected"
    :aria-controls="controls"
    @click="$emit('select', $event)"
  >
    <slot />
  </button>
</template>
