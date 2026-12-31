<script setup lang="ts">
defineProps<{
  id: string
  label: string
  checked: boolean
  disabled?: boolean
  busy?: boolean
  hint?: string
  status?: string
}>()
defineEmits<{ change: [checked: boolean] }>()
</script>

<template>
  <label :for="id" class="setting-switch" :data-disabled="disabled || busy">
    <span class="setting-switch__copy">
      <strong :id="`${id}-label`">{{ label }}</strong>
      <small v-if="hint" :id="`${id}-hint`">{{ hint }}</small>
    </span>
    <span v-if="status" class="setting-switch__status" aria-live="polite">{{ status }}</span>
    <input
      :id="id"
      type="checkbox"
      role="switch"
      class="setting-switch__control"
      :checked="checked"
      :disabled="disabled || busy"
      :aria-busy="busy"
      :aria-labelledby="`${id}-label`"
      :aria-describedby="hint ? `${id}-hint` : undefined"
      @change="$emit('change', ($event.target as HTMLInputElement).checked)"
    />
  </label>
</template>

<style scoped>
.setting-switch {
  display: flex;
  align-items: center;
  gap: 8px 12px;
  font-size: .85rem;
  min-width: 0;
  max-width: 100%;
  cursor: pointer;
}
.setting-switch[data-disabled="true"] { cursor: default; }
.setting-switch__copy { display: grid; min-width: 0; overflow-wrap: anywhere; }
.setting-switch__copy small,
.setting-switch__status { color: var(--muted); font-size: .78rem; }
.setting-switch__status { white-space: nowrap; }
.setting-switch__control {
  appearance: none;
  flex: none;
  width: 40px;
  height: 22px;
  margin: 0 0 0 auto;
  position: relative;
  border-radius: 999px;
  background: var(--border);
  cursor: inherit;
}
.setting-switch__control::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: white;
  box-shadow: 0 1px 2px rgb(0 0 0 / .3);
}
.setting-switch__control:checked { background: var(--accent); }
.setting-switch__control:checked::after { left: 21px; }
.setting-switch__control:disabled { opacity: .55; }
</style>
