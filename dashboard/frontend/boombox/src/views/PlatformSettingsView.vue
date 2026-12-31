<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getPlatformSettings, savePlatformSettings, type PlatformSettings } from '../api'
import { store } from '../store'
import DiscordNotifications from '../components/DiscordNotifications.vue'

const providerFields = [
  { name: 'TRIAGE_PROVIDER', label: 'Query Analysis Provider', options: { jev: 'TypeSafe Jev', copilot: 'GitHub Copilot' } },
  { name: 'AI_PROVIDER', label: 'Remediation Provider', options: { openai: 'OpenAI', copilot: 'GitHub Copilot' } },
  { name: 'JEV_MODEL', label: 'TypeSafe Jev Model' },
  { name: 'OPENAI_MODEL', label: 'OpenAI Model' },
  { name: 'OPENAI_REASONING_EFFORT', label: 'OpenAI Reasoning Effort', options: { minimal: 'Minimal', low: 'Low', medium: 'Medium', high: 'High' } },
  { name: 'JUDGE_MODEL', label: 'Script Review Model', placeholder: 'Use OpenAI Model' },
  { name: 'COPILOT_MODEL', label: 'GitHub Copilot Model' },
] as const
const credentials = [
  { name: 'OPENAI_API_KEY', label: 'OpenAI API Key' },
  { name: 'TYPESAFE_API_KEY', label: 'TypeSafe API Key' },
  {
    name: 'COPILOT_GITHUB_TOKEN',
    label: 'GitHub Copilot Token',
    hint: 'Optional if the API process already has a GitHub CLI login.',
  },
]

const settings = ref<PlatformSettings>()
const values = ref<Record<string, string>>({})
const secrets = ref<Record<string, string>>({})
const adminKey = ref('')
const busy = ref(false)
const error = ref('')
const confirmation = ref('')
const secureConnection = location.protocol === 'https:' || ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
const editing = computed(() => Boolean(settings.value?.editable) && (store.usingMock || secureConnection))
const changes = computed(() => {
  const edited: Record<string, string> = {}
  for (const [name, value] of Object.entries(values.value)) {
    if (settings.value?.values[name] !== value.trim()) edited[name] = value.trim()
  }
  for (const [name, value] of Object.entries(secrets.value)) {
    if (value.trim()) edited[name] = value.trim()
  }
  return edited
})

watch(() => store.usingMock, async (_demo, _previous, onCleanup) => {
  let cancelled = false
  onCleanup(() => { cancelled = true })
  settings.value = undefined
  error.value = ''
  try {
    const config = await getPlatformSettings()
    if (!cancelled) {
      settings.value = config
      values.value = { ...config.values }
    }
  } catch {
    if (!cancelled) error.value = 'Could not load platform settings from the server.'
  }
}, { immediate: true })

async function save() {
  busy.value = true
  error.value = ''
  confirmation.value = ''
  try {
    const config = await savePlatformSettings(changes.value, adminKey.value)
    settings.value = config
    values.value = { ...config.values }
    store.discordConfigured = Boolean(config.configured.DISCORD_WEBHOOK_URL)
    confirmation.value = store.usingMock ? 'Settings saved in this demo tab.' : 'Settings saved for this deployment.'
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Could not save platform settings.'
  } finally {
    secrets.value = {}
    adminKey.value = ''
    busy.value = false
  }
}
</script>

<template>
  <section class="platform-settings" aria-labelledby="platform-settings-title">
    <header>
      <h2 id="platform-settings-title">Platform Settings</h2>
      <p>These settings apply to everyone using this Boombox server.</p>
    </header>

    <form v-if="settings" @submit.prevent="save">
      <fieldset>
        <legend>Discord</legend>
        <DiscordNotifications />
        <label class="field" for="discord-webhook">
          <span>Discord Webhook <small>{{ settings.configured.DISCORD_WEBHOOK_URL ? 'Configured' : 'Not Configured' }}</small></span>
          <input id="discord-webhook" v-model="secrets.DISCORD_WEBHOOK_URL" type="password" autocomplete="new-password"
            spellcheck="false" :disabled="!editing || busy" placeholder="Enter a replacement webhook URL" />
        </label>
      </fieldset>

      <fieldset>
        <legend>AI Providers and Models</legend>
        <div class="fields">
          <label v-for="field in providerFields" :key="field.name" class="field">
            <span>{{ field.label }}</span>
            <select v-if="'options' in field" v-model="values[field.name]" :disabled="!editing || busy">
              <option v-for="(label, option) in field.options" :key="option" :value="option">{{ label }}</option>
            </select>
            <input v-else v-model="values[field.name]" type="text" autocomplete="off" spellcheck="false"
              :placeholder="'placeholder' in field ? field.placeholder : undefined" :disabled="!editing || busy" />
          </label>
        </div>
      </fieldset>

      <fieldset>
        <legend>Provider Credentials</legend>
        <p>Saved values are hidden. Leave a field blank to keep its current value.</p>
        <div class="fields">
          <label v-for="field in credentials" :key="field.name" class="field">
            <span>{{ field.label }} <small>{{ settings.configured[field.name] ? 'Configured' : field.hint ? 'No Explicit Token' : 'Not Configured' }}</small></span>
            <input v-model="secrets[field.name]" type="password" autocomplete="new-password"
              :disabled="!editing || busy" placeholder="Enter a replacement value" />
            <small v-if="field.hint">{{ field.hint }}</small>
          </label>
        </div>
      </fieldset>

      <div class="save">
        <p v-if="!settings.editable">Set the admin and encryption keys on the server to enable editing.</p>
        <p v-else-if="!editing">Open this page over HTTPS to save settings.</p>
        <template v-else>
          <label v-if="!store.usingMock" class="field">
            <span>Platform Settings Key</span>
            <input v-model="adminKey" type="password" autocomplete="off" :disabled="busy" required />
          </label>
          <button type="submit" :disabled="busy || !Object.keys(changes).length || (!store.usingMock && !adminKey)">
            {{ busy ? 'Saving…' : 'Save Settings' }}
          </button>
        </template>
      </div>
    </form>

    <p v-else-if="!error" role="status">Loading platform settings…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="confirmation" role="status">{{ confirmation }}</p>
  </section>
</template>

<style scoped>
.platform-settings { max-width: 740px; display: grid; gap: 14px; }
h2 { margin: 0; font-size: 1.25rem; }
p, small { color: var(--muted); font-size: .85rem; }
p { margin: 4px 0 0; }
form { display: grid; gap: 14px; }
fieldset { min-width: 0; margin: 0; padding: 14px 16px 16px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
legend { padding: 0 6px; font-weight: 650; }
.fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 12px; }
p + .fields, fieldset > .field { margin-top: 12px; }
.field { min-width: 0; display: grid; gap: 5px; font-size: .9rem; }
.field span { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: baseline; }
.field input, .field select, .save button {
  min-width: 0; padding: 8px 10px; border: 1px solid var(--border); border-radius: 6px;
  background: var(--bg); color: var(--text); font: inherit;
}
.save { display: flex; flex-wrap: wrap; align-items: end; gap: 12px; }
.save .field { flex: 1 1 220px; }
.save button { background: var(--accent); color: var(--bg); font-weight: 650; cursor: pointer; }
.save button:disabled { opacity: .5; cursor: default; }
.error { color: var(--status-denied); }
</style>
