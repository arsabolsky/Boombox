import type { Endpoint, QueryChange, QueryHistory, QueryReportSummary, Remediation } from './types'

export const ACTIVITY_LABEL = { report: 'Query Reports', change: 'Observed Changes', fix: 'Fix Events' }

type Tone = 'neutral' | 'warning' | 'danger' | 'success'

type ActivitySummary = {
  id: string
  at: string
  event: string
  title: string
  detail?: string
  tone: Tone
}

const FIX_EVENTS = {
  created: { event: 'Fix Proposed', detail: 'The fix was added to the review queue.', tone: 'neutral' },
  approved: { event: 'Fix Approved', detail: 'Approval made the script available for the client to pick up.', tone: 'neutral' },
  denied: { event: 'Fix Denied', detail: 'The fix was declined during review.', tone: 'neutral' },
  delivered: { event: 'Script Sent', detail: 'Boombox sent the script when the client asked for work.', tone: 'neutral' },
  succeeded: { event: 'Script Succeeded', detail: 'The client reported a successful run.', tone: 'success' },
  failed: { event: 'Script Failed', detail: 'The client reported a failed run.', tone: 'danger' },
} as const

export type DeviceActivity = ActivitySummary & (
  | { kind: 'report'; report: QueryReportSummary }
  | { kind: 'change'; change: QueryChange }
  | { kind: 'fix'; fix: Remediation }
)

function fixActivity(fix: Remediation): DeviceActivity[] {
  const items: DeviceActivity[] = []

  function add(step: string, at: string | null | undefined, phase: keyof typeof FIX_EVENTS) {
    if (!at) return
    items.push({ id: `fix-${fix.id}-${step}`, kind: 'fix', fix, at, title: fix.title, ...FIX_EVENTS[phase] })
  }

  add('created', fix.created_at, 'created')
  if (fix.reviewed_at) add('reviewed', fix.reviewed_at, fix.status === 'denied' ? 'denied' : 'approved')
  add('delivered', fix.delivered_at, 'delivered')
  if (fix.execution_status === 'succeeded' || fix.execution_status === 'failed') {
    add('reported', fix.reported_at, fix.execution_status)
  }
  return items
}

export function buildDeviceActivity(device: Endpoint, fixes: Remediation[], history: QueryHistory) {
  const items = fixes.filter((fix) => fix.client_id === device.client_id).flatMap(fixActivity)
  for (const report of history.reports) {
    const count = report.query_summary.length
    const errors = report.query_summary.filter((query) => query.failed).length
    const queryCount = `${count} ${count === 1 ? 'query' : 'queries'}`
    items.push({
      id: `report-${report.id}`, kind: 'report', report, at: report.received_at,
      event: 'Query Report Received', title: `Query Report #${report.id}`,
      detail: errors ? `${queryCount} · ${errors} failed` : queryCount,
      tone: errors ? 'warning' : 'neutral',
    })
  }
  for (const change of history.changes) {
    items.push({
      id: `change-${change.id}`, kind: 'change', change, at: change.received_at,
      event: 'Change Observed', title: change.query_name, tone: 'neutral',
    })
  }
  return items.sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
}
