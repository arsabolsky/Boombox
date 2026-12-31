import { demo } from './demoData'
import type { ClientQuery, DefaultQuery, Endpoint, NewRemediation, QueryHistory, QueryReport, Remediation, UsageSummary } from './types'

const BASE = '/api/v1'

/**
 * The dashboard talks to the Boombox API (server/api) through nginx, or the Vite
 * proxy when developing (see vite.config.ts). When the backend isn't running on dev, we fall
 * back to local mock data so the UI still looks populated. `usingMock` lets the
 * UI show a small "demo data" banner.
 */
const forceDemo = new URLSearchParams(window.location.search).get('demo') === '1'
export const state = { usingMock: forceDemo }

/**
 * A readable message from an error response. The API answers {"detail": "..."}, or for
 * a request in the wrong format FastAPI's list: {"detail": [{"loc": [...], "msg": "..."}]}.
 */
async function errorMessage(res: Response): Promise<string> {
  const text = await res.text().catch(() => '')
  try {
    const detail = JSON.parse(text)?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail
        .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join('.') || 'request'}: ${d.msg}`)
        .join('; ')
    }
  } catch {
    // not JSON: fall through
  }
  return `${res.status} ${res.statusText} ${text}`.trim()
}

async function tryFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    throw new Error(await errorMessage(res))
  }
  return res.json() as Promise<T>
}

/** Ping the API's /health endpoint. Returns round-trip ms, or null if down. */
export async function checkHealth(): Promise<number | null> {
  if (state.usingMock) return 18
  const t0 = performance.now()
  try {
    const res = await fetch('/health')
    if (!res.ok) return null
    const body = await res.json()
    return body?.status === 'ok' ? Math.round(performance.now() - t0) : null
  } catch {
    return null
  }
}

export async function loadInventory() {
  if (forceDemo) return demo.inventory()
  const [items, endpoints] = await Promise.all([
    tryFetch<Remediation[]>(`${BASE}/remediations`),
    tryFetch<Endpoint[]>(`${BASE}/endpoints`),
  ])
  return { items, endpoints }
}

async function review(
  id: number,
  action: 'approve' | 'deny',
  reviewedBy: string,
): Promise<Remediation> {
  if (state.usingMock) return demo.review(id, action, reviewedBy)
  return tryFetch<Remediation>(`${BASE}/remediations/${id}/${action}`, {
    method: 'POST',
    body: JSON.stringify({ reviewed_by: reviewedBy }),
  })
}

export function approveRemediation(id: number, reviewedBy: string) {
  return review(id, 'approve', reviewedBy)
}

export function denyRemediation(id: number, reviewedBy: string) {
  return review(id, 'deny', reviewedBy)
}

/**
 * Persist an edited remediation script. Returns the updated remediation. In mock
 * mode this just echoes the new script back so the UI updates locally.
 */
export async function saveRemediationScript(
  id: number,
  script: string,
): Promise<Partial<Remediation>> {
  if (state.usingMock) return demo.editScript(id, script)
  return tryFetch<Remediation>(`${BASE}/remediations/${id}/script`, {
    method: 'PUT',
    body: JSON.stringify({ proposed_script: script }),
  })
}

// ----- One fix, queries, custom remediation scripts, client status ------------------------

/** The latest version of one fix (its status may have changed since the list loaded). */
export async function getRemediation(id: number): Promise<Remediation> {
  if (state.usingMock) return demo.getFix(id)
  return tryFetch<Remediation>(`${BASE}/remediations/${id}`)
}

/** A custom remediation script for one client. It starts as pending review. */
export async function createRemediation(body: NewRemediation): Promise<{ id: number }> {
  if (state.usingMock) return demo.addFix(body)
  return tryFetch<{ id: number }>(`${BASE}/remediations`, { method: 'POST', body: JSON.stringify(body) })
}

/** Every query one client has, on or off. */
export async function listClientQueries(clientId: string): Promise<ClientQuery[]> {
  if (state.usingMock) return demo.queries(clientId)
  return tryFetch<ClientQuery[]>(`${BASE}/clients/${clientId}/queries`)
}

/** The ready-made queries for an OS ("linux" or "windows"). */
export async function listDefaultQueries(os: 'linux' | 'windows'): Promise<DefaultQuery[]> {
  if (state.usingMock) return demo.catalog(os)
  return tryFetch<DefaultQuery[]>(`${BASE}/default-queries?os=${os}`)
}

export async function createClientQuery(
  clientId: string,
  name: string,
  sql: string,
  source: 'default' | 'custom',
  enabled = true,
  changeOptions?: { track_changes: boolean; comparison_keys: string[] },
) {
  if (state.usingMock) return demo.addQuery(clientId, name, sql, source)
  return tryFetch<{ query_id: number }>(`${BASE}/client-queries`, {
    method: 'POST',
    body: JSON.stringify({ client_id: clientId, query_name: name, query_configuration: { query: sql, source, ...changeOptions }, enabled }),
  })
}

/** Send a request that answers 204 No Content. */
async function send(url: string, method: string): Promise<void> {
  const res = await fetch(url, { method })
  if (!res.ok) throw new Error(await errorMessage(res))
}

export async function deleteClientQuery(queryId: number): Promise<void> {
  if (state.usingMock) return demo.removeQuery(queryId)
  return send(`${BASE}/client-queries/${queryId}`, 'DELETE')
}

/** Disable a client (it stops getting queries and fixes) or enable it again. */
export async function setClientStatus(clientId: string, action: 'disable' | 'enable') {
  if (state.usingMock) return demo.setClientStatus(clientId, action)
  return tryFetch<{ client_id: string; status: string }>(`${BASE}/clients/${clientId}/${action}`, { method: 'POST' })
}

/**
 * Change a query's SQL or name, or turn it on/off. Keeps any other keys in its
 * configuration. Changing a default query's SQL or name makes it a custom query.
 */
export async function updateClientQuery(
  q: ClientQuery,
  sql: string,
  enabled: boolean,
  name: string = q.query_name,
  changeOptions?: { track_changes: boolean; comparison_keys: string[] },
): Promise<ClientQuery> {
  if (state.usingMock) return demo.updateQuery(q.query_id, name, sql, enabled)
  const edited = sql !== (q.query_configuration.query ?? '') || name !== q.query_name
  const source = edited ? 'custom' : q.query_configuration.source
  return tryFetch<ClientQuery>(`${BASE}/client-queries/${q.query_id}`, {
    method: 'PUT',
    body: JSON.stringify({
      query_configuration: { ...q.query_configuration, query: sql, source, ...changeOptions },
      enabled,
      ...(name !== q.query_name ? { query_name: name } : {}),
    }),
  })
}

// ----- Auto-approve and AI cost ----------------------------------------------------

export interface DashboardSettings {
  auto_approve: boolean
  discord_notifications_enabled: boolean
  discord_webhook_configured: boolean
}

export async function getSettings(): Promise<DashboardSettings> {
  if (state.usingMock) return demo.settings()
  return tryFetch<DashboardSettings>(`${BASE}/settings`, { cache: 'no-store' })
}

export async function setDiscordNotifications(on: boolean): Promise<DashboardSettings> {
  if (state.usingMock) return demo.setNotifications(on)
  return tryFetch<DashboardSettings>(`${BASE}/settings`, {
    method: 'PUT',
    body: JSON.stringify({ discord_notifications_enabled: on }),
  })
}

export async function getAutoApprove(): Promise<boolean> {
  if (state.usingMock) return false
  return (await tryFetch<{ auto_approve: boolean }>(`${BASE}/settings`)).auto_approve
}

export async function setAutoApprove(on: boolean): Promise<boolean> {
  if (state.usingMock) return demo.setAutoApprove(on)
  const res = await tryFetch<{ auto_approve: boolean }>(`${BASE}/settings`, {
    method: 'PUT',
    body: JSON.stringify({ auto_approve: on }),
  })
  return res.auto_approve
}

export async function getUsage(days: number): Promise<UsageSummary> {
  if (state.usingMock) return demo.usage(days)
  return tryFetch<UsageSummary>(`${BASE}/usage?days=${days}`)
}

export interface PlatformSettings {
  editable: boolean
  values: Record<string, string>
  configured: Record<string, boolean>
}

const demoPlatformSettings: PlatformSettings = {
  editable: true,
  values: {
    TRIAGE_PROVIDER: 'jev',
    AI_PROVIDER: 'openai',
    JEV_MODEL: 'jev-latest',
    OPENAI_MODEL: 'gpt-6.1-sol',
    OPENAI_REASONING_EFFORT: 'low',
    JUDGE_MODEL: '',
    COPILOT_MODEL: 'auto',
  },
  configured: {
    DISCORD_WEBHOOK_URL: true,
    OPENAI_API_KEY: true,
    TYPESAFE_API_KEY: true,
    COPILOT_GITHUB_TOKEN: false,
  },
}

export async function getPlatformSettings(): Promise<PlatformSettings> {
  if (state.usingMock) return structuredClone(demoPlatformSettings)
  return tryFetch<PlatformSettings>(`${BASE}/platform-settings`, { cache: 'no-store' })
}

export async function savePlatformSettings(changes: Record<string, string>, key: string): Promise<PlatformSettings> {
  if (state.usingMock) {
    for (const [name, value] of Object.entries(changes)) {
      if (name in demoPlatformSettings.values) demoPlatformSettings.values[name] = value
      if (name in demoPlatformSettings.configured) demoPlatformSettings.configured[name] = Boolean(value)
    }
    return getPlatformSettings()
  }
  return tryFetch<PlatformSettings>(`${BASE}/platform-settings`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', 'X-Settings-Key': key },
    body: JSON.stringify(changes),
  })
}

export function getQueryHistory(clientId: string, before?: number) {
  const query = before == null ? '' : `?before=${before}`
  return tryFetch<QueryHistory>(`${BASE}/clients/${clientId}/query-history${query}`, { cache: 'no-store' })
}

export function getQueryReport(clientId: string, reportId: number) {
  return tryFetch<QueryReport>(`${BASE}/clients/${clientId}/query-reports/${reportId}`, { cache: 'no-store' })
}
