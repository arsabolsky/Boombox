<script setup lang="ts">
import { computed } from 'vue'
import { changeDiscordNotifications, store } from '../store'

const enabled = computed(() => store.discordEnabled === true && store.discordConfigured)
const status = computed(() => {
  if (store.discordSaving) return 'Saving...'
  if (store.discordEnabled === null) return store.settingsError ? 'Unavailable' : 'Loading...'
  if (!store.discordConfigured) return 'Not configured'
  return enabled.value ? 'On' : 'Off'
})
const hint = computed(() => {
  if (store.discordEnabled === null) return 'Notification status has not been loaded from the server.'
  if (!store.discordConfigured) return 'Set DISCORD_WEBHOOK_URL on the server to enable Discord notifications.'
  return 'Send newly generated alerts to Discord'
})
</script>

<template>
  <div class="discord" :title="hint">
    <span class="discord__label" id="discord-label">Discord notifications</span>
    <span class="discord__status" aria-live="polite">{{ status }}</span>
    <button
      type="button"
      class="discord__switch"
      role="switch"
      aria-labelledby="discord-label"
      :aria-checked="enabled"
      :aria-busy="store.discordSaving"
      :disabled="store.loading || store.discordSaving || store.discordEnabled === null || !store.discordConfigured || store.usingMock"
      @click="changeDiscordNotifications"
    >
      <span class="discord__thumb" />
    </button>
  </div>
</template>

<style scoped>
.discord {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.78rem;
}
.discord__label {
  color: var(--text);
}
.discord__status {
  color: var(--muted);
  min-width: 2em;
}
.discord__switch {
  display: flex;
  align-items: center;
  flex: none;
  width: 38px;
  height: 22px;
  padding: 3px;
  border: 0;
  border-radius: 999px;
  background: var(--border);
  cursor: pointer;
  transition: background 0.15s ease;
}
.discord__thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.3);
  transition: transform 0.15s ease;
}
.discord__switch[aria-checked='true'] {
  background: var(--accent);
}
.discord__switch[aria-checked='true'] .discord__thumb {
  transform: translateX(16px);
}
.discord__switch:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.discord__switch:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
@media (prefers-reduced-motion: reduce) {
  .discord__switch, .discord__thumb {
    transition: none;
  }
}
</style>
