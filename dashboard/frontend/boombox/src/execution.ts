import type { Remediation } from './types'

export const EXECUTION_LABEL = {
  failed: 'Failed',
  delivered: 'Awaiting Report',
  succeeded: 'Succeeded',
  awaiting_delivery: 'Awaiting Delivery',
  legacy_delivery: 'Legacy Delivery',
  unavailable: 'Unavailable',
  not_scheduled: 'Not Scheduled',
}

export type ExecutionState = keyof typeof EXECUTION_LABEL

export function executionState(item: Remediation): ExecutionState {
  switch (item.execution_status) {
    case 'delivered':
    case 'succeeded':
    case 'failed':
      return item.execution_status
  }

  // Older servers used "executed" when handing the script to the client.
  if (item.status === 'executed') return 'legacy_delivery'
  if (item.status !== 'approved') return 'not_scheduled'
  if (item.execution_status === null) return 'awaiting_delivery'
  return 'unavailable'
}
