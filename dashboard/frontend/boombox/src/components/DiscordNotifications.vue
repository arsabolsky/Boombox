<script setup lang="ts">
import { computed } from 'vue'
import SettingSwitch from './SettingSwitch.vue'
import { changeDiscordNotifications, store } from '../store'

const enabled = computed(() => store.discordEnabled === true && store.discordConfigured)
const status = computed(() => {
  if (store.discordSaving) return 'Saving…'
  if (store.discordEnabled === null) return store.settingsError ? 'Unavailable' : 'Loading…'
  if (!store.discordConfigured) return 'Not Configured'
  return enabled.value ? 'On' : 'Off'
})
const hint = computed(() => {
  if (store.discordEnabled === null) return 'Notification status has not been loaded from the server.'
  if (!store.discordConfigured) return 'Set DISCORD_WEBHOOK_URL in the project .env file, then recreate the API service.'
  return 'Send newly generated alerts from all devices to Discord.'
})
</script>

<template>
  <SettingSwitch
    id="discord-notifications"
    label="Discord Notifications"
    :hint="hint"
    :status="status"
    :checked="enabled"
    :busy="store.discordSaving"
    :disabled="store.loading || store.autoApproveSaving || store.discordEnabled === null || !store.discordConfigured"
    @change="changeDiscordNotifications"
  />
</template>
