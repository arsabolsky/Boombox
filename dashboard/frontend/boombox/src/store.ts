import { reactive } from 'vue'
import type { Endpoint, NewRemediation, Remediation } from './types'
import {
  approveRemediation,
  createRemediation,
  denyRemediation,
  getAutoApprove,
  getRemediation,
  setAutoApprove,
  listEndpoints,
  listRemediations,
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
  usingMock: false,
  /** Saved as reviewed_by on every review. There's no login, so it's always the same. */
  reviewer: 'dashboard',
  /** When on, fixes the LLM judge approves are approved without a person (server setting). */
  autoApprove: false,
  lastLoaded: null as Date | null,
})

export async function load() {
  store.loading = true
  store.error = null
  try {
    const [items, endpoints] = await Promise.all([listRemediations(), listEndpoints()])
    store.items = items
    store.endpoints = endpoints
    store.usingMock = apiState.usingMock
    store.autoApprove = await getAutoApprove().catch(() => false)
    store.lastLoaded = new Date()
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
  } finally {
    store.loading = false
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
 * its panel shows the current status (an approved fix becomes "executed" once its
 * client picks it up). Quietly does nothing with demo data or if the request fails.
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
  store.error = null
  try {
    store.autoApprove = await setAutoApprove(on)
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
  }
}

export const SEVERITY_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
}
