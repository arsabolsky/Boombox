// Fictional reports use the same hostnames as the dashboard inventory.
export interface ExampleQuery {
  name: string
  rows: Record<string, string>[]
  error?: string
}

export const analysisLabels = {
  completed: 'Completed',
  pending: 'Pending',
  unavailable: 'Unavailable',
  failed: 'Failed',
}
type AnalysisStatus = keyof typeof analysisLabels

export interface ExampleReport {
  id: number
  host: string
  os: string
  receivedAt: string
  triage: AnalysisStatus
  queries: ExampleQuery[]
}

const now = Date.now()
function report(id: number, host: string, os: string, minutes: number, triage: AnalysisStatus, queries: ExampleQuery[]): ExampleReport {
  return { id, host, os, receivedAt: new Date(now - minutes * 60_000).toISOString(), triage, queries }
}

const inventory = { name: 'InventoryRefresh', action: 'inventory.exe --refresh', enabled: '1' }
const support = { name: 'SystemUpdater', action: 'support-inventory.exe --scan', enabled: '1' }
const backup = { path: '/etc/cron.d/backup', command: '/opt/maintenance/backup.sh' }
const newCron = { path: '/etc/cron.d/metrics', command: '/opt/monitoring/collect-metrics.sh' }
const tasks = (...rows: ExampleQuery['rows']) => ({ name: 'scheduled_tasks', rows })
const cron = (...rows: ExampleQuery['rows']) => ({ name: 'cron_jobs', rows })
const listeners = (...rows: ExampleQuery['rows']) => ({ name: 'listening_ports', rows })
const services = (...rows: ExampleQuery['rows']) => ({ name: 'services', rows })
const processes = (...rows: ExampleQuery['rows']) => ({ name: 'processes', rows })
const admins = (...rows: ExampleQuery['rows']) => ({ name: 'local_admins', rows })
const queryError = (name: string, error: string): ExampleQuery => ({ name, error, rows: [] })

const webListener = { pid: '730', port: '443', address: '0.0.0.0' }
const metricsListener = { pid: '3150', port: '9100', address: '127.0.0.1' }
const runnerServiceBefore = { id: 'ci-agent.service', active_state: 'inactive' }
const runnerServiceAfter = { id: 'ci-agent.service', active_state: 'active' }
const administrator = { username: 'Administrator', group: 'Administrators' }
const backupAdmin = { username: 'svc_backup', group: 'Administrators' }
const proxy = { pid: '730', name: 'nginx', path: '/usr/sbin/nginx' }
const runner = { pid: '812', name: 'build-agent', path: '/opt/ci/agent' }

export const reports = [
  report(1050, 'FIN-LAPTOP-07', 'Windows', 2, 'unavailable', [
    tasks(inventory, support),
    { name: 'local_admins', rows: [], error: 'Access denied while reading group membership.' },
    listeners(),
  ]),
  report(1049, 'web-prod-01', 'Linux', 3, 'completed', [
    listeners(webListener, metricsListener),
    processes(proxy, { pid: '1201', name: 'sshd', path: '/usr/sbin/sshd' }),
  ]),
  report(1048, 'build-runner-02', 'Linux', 4, 'pending', [
    { name: 'processes', rows: [{ pid: '812', name: 'build-agent', path: '/opt/ci/agent' }] },
    cron(),
  ]),
  report(1047, 'DESKTOP-01', 'Windows', 5, 'failed', [
    { name: 'processes', rows: [{ pid: '5124', name: 'powershell.exe', path: 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe' }] },
    tasks(inventory),
  ]),
  report(1046, 'db-prod-01', 'Linux', 10, 'completed', [cron(backup, newCron)]),
  report(1045, 'dev-ws-03', 'Linux', 13, 'completed', [
    { name: 'network_connections', rows: [{ process_name: 'resolver', remote_address: '192.0.2.40', remote_port: '53' }] },
    listeners({ pid: '221', port: '22', address: '127.0.0.1' }),
  ]),
  report(1042, 'FIN-LAPTOP-07', 'Windows', 24, 'completed', [
    tasks(inventory, support), { name: 'local_admins', rows: [{ username: 'Administrator', group: 'Administrators' }] },
  ]),
  report(1041, 'FIN-LAPTOP-07', 'Windows', 27, 'completed', [tasks(inventory)]),
  report(1040, 'db-prod-01', 'Linux', 33, 'completed', [cron(backup)]),
  report(1039, 'mkt-workstation-04', 'Linux', 39, 'completed', [
    { name: 'admin_users', rows: [{ username: 'root', uid: '0' }] },
    listeners(),
  ]),
  report(1066, 'DESKTOP-01', 'Windows', 1, 'pending', [
    processes({ pid: '1632', name: 'explorer.exe', path: 'C:/Windows/explorer.exe' }),
    tasks(inventory),
    listeners(),
  ]),
  report(1065, 'build-runner-02', 'Linux', 2.5, 'completed', [
    services(runnerServiceAfter), processes(runner),
    queryError('cron_jobs', 'The query exceeded its time limit.'),
  ]),
  report(1064, 'web-prod-01', 'Linux', 7, 'completed', [
    listeners(webListener, metricsListener), processes(proxy),
  ]),
  report(1063, 'mkt-workstation-04', 'Linux', 8, 'completed', [
    processes({ pid: '1862', name: 'firefox', path: '/usr/lib/firefox/firefox' }),
    listeners(),
  ]),
  report(1062, 'build-runner-02', 'Linux', 11, 'completed', [
    services(runnerServiceBefore), cron(),
  ]),
  report(1061, 'DESKTOP-01', 'Windows', 15, 'completed', [
    tasks(inventory), admins(administrator),
    queryError('services', 'The service inventory could not be read.'),
  ]),
  report(1060, 'web-prod-01', 'Linux', 17, 'completed', [
    listeners(webListener), processes(proxy),
  ]),
  report(1059, 'dev-ws-03', 'Linux', 21, 'failed', [
    listeners({ pid: '221', port: '22', address: '127.0.0.1' }),
    processes({ pid: '221', name: 'sshd', path: '/usr/sbin/sshd' }),
  ]),
  report(1058, 'FIN-LAPTOP-07', 'Windows', 44, 'completed', [
    tasks(inventory), admins(administrator),
  ]),
  report(1057, 'db-prod-01', 'Linux', 55, 'unavailable', [
    cron(backup), queryError('processes', 'The endpoint did not include process results.'),
  ]),
  report(1056, 'dev-ws-03', 'Linux', 71, 'completed', [
    cron(), listeners({ pid: '221', port: '22', address: '127.0.0.1' }),
  ]),
  report(1055, 'web-prod-01', 'Linux', 92, 'completed', [
    services({ id: 'nginx.service', active_state: 'active' }), listeners(webListener),
  ]),
  report(1054, 'build-runner-02', 'Linux', 124, 'completed', [
    services(runnerServiceBefore), listeners(),
  ]),
  report(1038, 'HR-DESKTOP-02', 'Windows', 1562, 'completed', [admins(administrator)]),
  report(1037, 'HR-DESKTOP-02', 'Windows', 1590, 'completed', [admins(administrator, backupAdmin)]),
  report(1036, 'HR-DESKTOP-02', 'Windows', 1660, 'unavailable', [
    tasks(inventory), admins(administrator, backupAdmin),
  ]),
  report(1035, 'old-kiosk-01', 'Windows', 2440, 'completed', [
    tasks(inventory), listeners(),
  ]),
].sort((a, b) => b.receivedAt.localeCompare(a.receivedAt))

interface ExampleChange {
  title: string
  query: string
  host: string
  previous: number
  current: number
  before?: Record<string, string>
  after?: Record<string, string>
  followUp: string
}

export const changes: ExampleChange[] = [
  {
    title: 'New Scheduled Task Observed', query: 'scheduled_tasks', host: 'FIN-LAPTOP-07',
    previous: 1041, current: 1042, after: support,
    followUp: 'Check whether SystemUpdater matches a documented rollout. If the history is inconclusive, compare the configured executable with the device inventory.',
  },
  {
    title: 'New Cron Job Observed', query: 'cron_jobs', host: 'db-prod-01',
    previous: 1040, current: 1046, after: newCron,
    followUp: 'Check the monitoring rollout for an expected cron job on this database host. If it is unfamiliar, review the file owner and package inventory.',
  },
  {
    title: 'New Metrics Listener Observed', query: 'listening_ports', host: 'web-prod-01',
    previous: 1060, current: 1064, after: metricsListener,
    followUp: 'Confirm the metrics service was expected and is still bound to the loopback address.',
  },
  {
    title: 'Build Agent Service Changed State', query: 'services', host: 'build-runner-02',
    previous: 1062, current: 1065, before: runnerServiceBefore, after: runnerServiceAfter,
    followUp: 'Check the CI maintenance window and confirm the build agent was expected to restart.',
  },
  {
    title: 'Local Administrator No Longer Observed', query: 'local_admins', host: 'HR-DESKTOP-02',
    previous: 1037, current: 1038, before: backupAdmin,
    followUp: 'Confirm the account removal was intended. The device is now offline, so check again after it reconnects.',
  },
]

export function reportById(id: number) {
  return reports.find((entry) => entry.id === id)
}
