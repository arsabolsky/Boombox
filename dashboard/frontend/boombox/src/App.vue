<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { load, store } from './store'
import ReviewView from './views/ReviewView.vue'
import BacklogView from './views/BacklogView.vue'
import DashboardView from './views/DashboardView.vue'
import ClientsView from './views/ClientsView.vue'
import DiscordNotifications from './components/DiscordNotifications.vue'
import { assess } from './health'

type Page = 'review' | 'backlog' | 'dashboard' | 'clients' | 'settings'

const PAGES: { key: Page; label: string }[] = [
  { key: 'review', label: 'Review' },
  { key: 'backlog', label: 'Fix History' },
  { key: 'dashboard', label: 'Dashboard' },
  { key: 'clients', label: 'Devices' },
  { key: 'settings', label: 'Platform Settings' },
]

// Tiny hash router (#/review, #/backlog, #/dashboard, #/clients) so pages are linkable
// and the back button works, without pulling in vue-router.
const hash = ref(window.location.hash)
const page = computed<Page>(() => {
  const h = hash.value.replace(/^#\/?/, '').split('?')[0]
  if (h === 'evidence') return 'clients' // Older links open device activity.
  return PAGES.find((item) => item.key === h)?.key ?? 'review'
})
const params = computed(() => new URLSearchParams(hash.value.split('?')[1]))
const onHash = () => { hash.value = window.location.hash }

onMounted(() => {
  window.addEventListener('hashchange', onHash)
  load()
})
onBeforeUnmount(() => window.removeEventListener('hashchange', onHash))

const pendingCount = computed(
  () => store.items.filter((r) => r.status === 'pending_review').length,
)

const unhealthyCount = computed(
  () => store.endpoints.filter((e) => !['healthy', 'disabled'].includes(assess(e).health)).length,
)

const SUBTITLES: Record<Page, string> = {
  review: 'Approve or deny proposed fixes for recent alerts',
  backlog: 'Every fix that has been approved or denied',
  dashboard: 'System activity and review metrics',
  clients: 'Device inventory and activity',
  settings: 'Settings that apply across Boombox',
}
</script>

<template>
  <div class="app">
    <header class="topbar">
      <div class="brand">
        <span class="brand__mark">◈</span>
        <div>
          <h1 class="brand__name">Boombox</h1>
          <p class="brand__tag">{{ SUBTITLES[page] }}</p>
        </div>
      </div>

      <nav class="nav" aria-label="Pages">
        <a
          v-for="p in PAGES"
          :key="p.key"
          :href="`#/${p.key}`"
          class="nav__link"
          :class="{ 'nav__link--active': page === p.key }"
          :aria-current="page === p.key ? 'page' : undefined"
        >
          {{ p.label }}
          <span v-if="p.key === 'review' && pendingCount" class="nav__badge">{{ pendingCount }}</span>
          <span
            v-if="p.key === 'clients' && unhealthyCount"
            class="nav__badge nav__badge--bad"
            :title="`${unhealthyCount} devices need attention`"
          >{{ unhealthyCount }}</span>
        </a>
      </nav>

      <div class="topbar__right">
        <button class="refresh" :disabled="store.loading || store.discordSaving || store.autoApproveSaving" title="Refresh" @click="load">⟳</button>
      </div>
    </header>

    <div v-if="store.usingMock" class="banner banner--info">
      <strong>Demo Mode</strong> · Fictional data. Changes stay in this tab.
    </div>
    <div v-if="store.error" class="banner banner--error">{{ store.error }}</div>
    <div v-if="store.settingsError" class="banner banner--error" role="alert">{{ store.settingsError }}</div>

    <main>
      <ReviewView v-if="page === 'review'" />
      <BacklogView v-else-if="page === 'backlog'" />
      <DashboardView v-else-if="page === 'dashboard'" />
      <section v-else-if="page === 'settings'" class="platform-settings" aria-labelledby="platform-settings-title">
        <h2 id="platform-settings-title">Platform Settings</h2>
        <DiscordNotifications />
      </section>
      <ClientsView v-else :device-host="params.get('device')" :linked-fix="Number(params.get('fix')) || null" />
    </main>
  </div>
</template>

<style scoped>
.platform-settings {
  max-width: 640px;
  padding: 16px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
}
.platform-settings h2 { margin: 0 0 14px; font-size: 1.1rem; }
.app {
  max-width: 1320px;
  margin: 0 auto;
  padding: 20px;
}
.topbar {
  display: flex;
  align-items: center;
  gap: 16px 24px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand__mark {
  font-size: 1.6rem;
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 40%, transparent);
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  border-radius: 10px;
}
.brand__name {
  font-size: 1.25rem;
  margin: 0;
  line-height: 1.1;
}
.brand__tag {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--muted);
}
.nav {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 4px;
  border-radius: 10px;
}
.nav__link {
  color: var(--muted);
  text-decoration: none;
  padding: 7px 16px;
  border-radius: 7px;
  font-size: 0.88rem;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 7px;
}
.nav__link:hover {
  color: var(--text);
}
.nav__link--active {
  background: color-mix(in srgb, var(--accent) 16%, transparent);
  color: var(--text);
}
.nav__badge {
  font-size: 0.7rem;
  font-weight: 600;
  background: color-mix(in srgb, var(--status-pending) 22%, transparent);
  color: var(--status-pending);
  padding: 0 7px;
  border-radius: 999px;
}
.nav__badge--bad {
  background: color-mix(in srgb, var(--sev-critical) 22%, transparent);
  color: var(--sev-critical);
}
.topbar__right {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.refresh {
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text);
  width: 38px;
  height: 38px;
  border-radius: 8px;
  font-size: 1.1rem;
  cursor: pointer;
}
.refresh:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent);
}
.banner {
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 0.82rem;
  margin-bottom: 12px;
}
.banner code {
  font-family: var(--mono);
}
.banner--info {
  background: color-mix(in srgb, var(--accent) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 35%, transparent);
}
.banner--warn {
  background: color-mix(in srgb, var(--status-pending) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--status-pending) 35%, transparent);
  color: var(--status-pending);
}
.banner--error {
  background: color-mix(in srgb, var(--status-denied) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--status-denied) 35%, transparent);
  color: var(--status-denied);
}
@media (max-width: 720px) {
  .app { padding: 12px; }
  .nav { max-width: 100%; }
  .nav__link { padding: 7px 10px; }
  .brand { min-width: 0; }
  .brand__mark { flex: none; }
  .topbar__right { margin-left: 0; }
}
</style>
