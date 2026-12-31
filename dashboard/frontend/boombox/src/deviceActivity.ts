import { changes, reportById, reports, type ExampleReport } from './evidenceExamples'
import { EXECUTION_LABEL, executionState } from './execution'
import type { Endpoint, Remediation } from './types'

export const ACTIVITY_LABEL = { report: 'Query Report', change: 'Observed Change', fix: 'Remediation' }

type ActivitySummary = {
  id: string
  at: string
  title: string
  status: string
  tone: 'neutral' | 'warning' | 'danger' | 'success'
}

export type DeviceActivity = ActivitySummary & (
  | { kind: 'report'; report: ExampleReport }
  | { kind: 'change'; change: (typeof changes)[number] }
  | { kind: 'fix'; fix: Remediation }
)

function fixActivity(fix: Remediation): DeviceActivity[] {
  const items: DeviceActivity[] = []
  function add(
    step: string, at: string | null | undefined, title: string, status: string,
    tone: ActivitySummary['tone'] = 'neutral',
  ) {
    if (at) items.push({ id: `fix-${fix.id}-${step}`, kind: 'fix', fix, at, title, status, tone })
  }

  add('created', fix.created_at, fix.title, 'Proposed')
  if (fix.reviewed_at) {
    const denied = fix.status === 'denied'
    add('reviewed', fix.reviewed_at, fix.title, denied ? 'Denied' : 'Approved')
  }
  add('delivered', fix.delivered_at, fix.title, 'Delivered')
  if (fix.reported_at && (fix.execution_status === 'succeeded' || fix.execution_status === 'failed')) {
    add('reported', fix.reported_at, fix.title, EXECUTION_LABEL[executionState(fix)],
      fix.execution_status === 'failed' ? 'danger' : 'success')
  }
  return items
}

export function buildDeviceActivity(device: Endpoint, fixes: Remediation[], includeSamples: boolean) {
  const items = fixes.filter((fix) => fix.client_id === device.client_id).flatMap(fixActivity)

  if (includeSamples) {
    for (const report of reports.filter((report) => report.host === device.hostname)) {
      const errors = report.queries.filter((query) => query.error).length
      const status = errors ? `${errors} Query ${errors === 1 ? 'Error' : 'Errors'}` : 'Results Received'
      const tone = errors ? 'warning' : 'neutral'
      items.push({
        id: `report-${report.id}`, kind: 'report', report, at: report.receivedAt,
        title: `Query Report #${report.id}`, status, tone,
      })
    }

    for (const change of changes.filter((change) => change.host === device.hostname)) {
      const observation = reportById(change.current)
      if (!observation) continue
      const status = change.before && change.after ? 'Changed' : change.before ? 'Removed' : 'Added'
      items.push({
        id: `change-${change.current}`, kind: 'change', change,
        at: observation.receivedAt, title: change.title, status, tone: 'neutral',
      })
    }
  }

  return items.sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
}
