import { reactive } from 'vue'
import type { Endpoint, NewRemediation, Remediation } from './types'
import {
  approveRemediation,
  createRemediation,
  denyRemediation,
  getSettings,
  getRemediation,
  setAutoApprove,
  setDiscordNotifications,
  loadInventory,
  saveRemediationScript,
  state as apiState,
} from './api'

/**
 * Shared app state. All pages read from the
 * same list so an approval on one page shows up immediately on the others.
 */
export const store = reactive({
  items: [] as Remediation[],
  endpoints: [] as Endpoint[],
  loading: true,
  busy: false,
  error: null as string | null,
  usingMock: apiState.usingMock,
  /** Saved as reviewed_by on every review. There's no login, so it's always the same. */
  reviewer: 'dashboard',
  // Null means the server setting has not been loaded.
  autoApprove: null as boolean | null,
  autoApproveSaving: false,
  discordEnabled: null as boolean | null,
  discordConfigured: false,
  discordSaving: false,
  settingsError: null as string | null,
  lastLoaded: null as Date | null,
})

export async function load() {
  if (store.discordSaving || store.autoApproveSaving) return
  store.loading = true
  store.error = null
  try {
    const { items, endpoints } = await loadInventory()
    store.items = items
    store.endpoints = endpoints
    store.usingMock = apiState.usingMock
    store.lastLoaded = new Date()
    await refreshSettings()
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
  } finally {
    store.loading = false
  }
}

async function refreshSettings() {
  store.discordEnabled = null
  store.settingsError = null
  try {
    const settings = await getSettings()
    store.autoApprove = settings.auto_approve
    store.discordEnabled = settings.discord_notifications_enabled
    store.discordConfigured = settings.discord_webhook_configured
  } catch (e) {
    store.autoApprove = null
    store.settingsError = `Could not load dashboard settings: ${e instanceof Error ? e.message : String(e)}`
  }
}

export async function changeDiscordNotifications() {
  if (store.loading || store.discordSaving || store.autoApproveSaving || store.discordEnabled === null || !store.discordConfigured) return
  store.discordSaving = true
  store.settingsError = null
  try {
    const settings = await setDiscordNotifications(!store.discordEnabled)
    store.discordEnabled = settings.discord_notifications_enabled
    store.discordConfigured = settings.discord_webhook_configured
  } catch (e) {
    // A timeout can happen after the server saved it. Re-read rather than guess.
    await refreshSettings()
    const message = `Could not save notification settings: ${e instanceof Error ? e.message : String(e)}`
    store.settingsError = store.settingsError ? `${message}. ${store.settingsError}` : message
  } finally {
    store.discordSaving = false
  }
}

function applyReview(updated: Remediation, fallbackStatus: string) {
  const idx = store.items.findIndex((r) => r.id === updated.id)
  if (idx !== -1) {
    store.items[idx] = {
      ...store.items[idx]!,
      status: updated.status ?? fallbackStatus,
      reviewed_at: updated.reviewed_at ?? new Date().toISOString(),
      reviewed_by: updated.reviewed_by ?? store.reviewer,
    }
  }
}

async function review(id: number, action: 'approve' | 'deny') {
  store.busy = true
  store.error = null
  try {
    const res =
      action === 'approve'
        ? await approveRemediation(id, store.reviewer)
        : await denyRemediation(id, store.reviewer)
    applyReview(res, action === 'approve' ? 'approved' : 'denied')
    if (apiState.usingMock) await load()
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
  } finally {
    store.busy = false
  }
}

export const approve = (id: number) => review(id, 'approve')
export const deny = (id: number) => review(id, 'deny')

/**
 * Save an edited remediation script back to the server and update the shared
 * list so every page reflects the new script. Returns true on success.
 */
export async function saveScript(id: number, script: string): Promise<boolean> {
  store.busy = true
  store.error = null
  try {
    const res = await saveRemediationScript(id, script)
    const idx = store.items.findIndex((r) => r.id === id)
    if (idx !== -1) {
      store.items[idx] = {
        ...store.items[idx]!,
        proposed_script: res.proposed_script ?? script,
      }
    }
    return true
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
    return false
  } finally {
    store.busy = false
  }
}

/**
 * Re-read one fix from the server and update it everywhere, e.g. when it's opened, so
 * its panel shows the latest review decision and reported execution state.
 * Quietly does nothing with demo data or if the request fails.
 */
export async function refreshRemediation(id: number) {
  if (store.usingMock) return
  try {
    const fresh = await getRemediation(id)
    const idx = store.items.findIndex((r) => r.id === id)
    if (idx !== -1) store.items[idx] = fresh
  } catch {
    // keep what we have; the next full load will catch up
  }
}

/**
 * Save a fix written by hand, then reload so it shows up in the Review queue and the
 * client's counts. Returns the new fix's id, or throws with the API's message.
 */
export async function addRemediation(body: Omit<NewRemediation, 'created_by'>): Promise<number> {
  const { id } = await createRemediation({ ...body, created_by: store.reviewer })
  await load()
  return id
}

/** Turn auto-approve on or off on the server. */
export async function changeAutoApprove(on: boolean) {
  if (store.loading || store.autoApproveSaving || store.discordSaving || store.autoApprove === null) return
  store.autoApproveSaving = true
  store.settingsError = null
  try {
    store.autoApprove = await setAutoApprove(on)
  } catch (e) {
    await refreshSettings()
    const message = e instanceof Error ? e.message : String(e)
    store.settingsError = `Could not save AI auto-approval: ${message}`
  } finally {
    store.autoApproveSaving = false
  }
}

export const SEVERITY_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
}
