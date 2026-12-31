import type { ClientQuery, DefaultQuery, Endpoint, NewRemediation, Remediation, UsageSummary } from './types'

function minutesAgo(min: number): string {
  return new Date(Date.now() - min * 60_000).toISOString()
}

/**
 * The clients the mock alerts are attributed to. Matches the hosts in
 * MOCK_ENDPOINTS so the Review list, Backlog and Clients page line up in demo
 * mode. [client_id, hostname].
 */
const MOCK_CLIENTS: [string, string][] = [
  ['11111111-1111-4111-8111-111111111111', 'DESKTOP-01'],
  ['22222222-2222-4222-8222-222222222222', 'FIN-LAPTOP-07'],
  ['33333333-3333-4333-8333-333333333333', 'web-prod-01'],
  ['44444444-4444-4444-8444-444444444444', 'dev-ws-03'],
  ['55555555-5555-4555-8555-555555555555', 'db-prod-01'],
  ['66666666-6666-4666-8666-666666666666', 'HR-DESKTOP-02'],
  ['77777777-7777-4777-8777-777777777777', 'build-runner-02'],
  ['88888888-8888-4888-8888-888888888888', 'mkt-workstation-04'],
]

const MOCK: Remediation[] = [
  {
    id: 1,
    event_id: 101,
    title: 'Encoded PowerShell execution',
    summary:
      'powershell.exe launched with a base64 -EncodedCommand payload from an Office process. ' +
      'The decoded command downloads and executes a remote script, consistent with a phishing-driven loader.',
    proposed_script: null,
    severity: 'critical',
    status: 'pending_review',
    created_at: minutesAgo(6),
    reviewed_at: null,
    reviewed_by: null,
    client_id: MOCK_CLIENTS[0]![0],
    hostname: MOCK_CLIENTS[0]![1],
  },
  {
    id: 2,
    event_id: 102,
    title: 'New scheduled task persistence',
    summary:
      'A scheduled task "SystemUpdater" was registered to run a script in %APPDATA% every 10 minutes. ' +
      'Task name mimics a legitimate Windows service but points to an unsigned binary.',
    proposed_script: null,
    severity: 'high',
    status: 'pending_review',
    created_at: minutesAgo(22),
    reviewed_at: null,
    reviewed_by: null,
    client_id: MOCK_CLIENTS[1]![0],
    hostname: MOCK_CLIENTS[1]![1],
  },
  {
    id: 3,
    event_id: 103,
    title: 'SSH brute-force from external IP',
    summary:
      '41 failed SSH auth attempts in 90 seconds from 203.0.113.9 against the "deploy" account, ' +
      'followed by one success. Source IP is not in the allowlist.',
    proposed_script: null,
    severity: 'high',
    status: 'pending_review',
    created_at: minutesAgo(48),
    reviewed_at: null,
    reviewed_by: null,
    client_id: MOCK_CLIENTS[2]![0],
    hostname: MOCK_CLIENTS[2]![1],
  },
  {
    id: 4,
    event_id: 104,
    title: 'Unusual outbound DNS volume',
    summary:
      'Endpoint generated ~3x normal DNS traffic to a single rotating subdomain pattern. ' +
      'Possible DNS tunneling / C2 beaconing, though could also be a misconfigured client.',
    proposed_script: null,
    severity: 'medium',
    status: 'pending_review',
    created_at: minutesAgo(95),
    reviewed_at: null,
    reviewed_by: null,
    client_id: MOCK_CLIENTS[3]![0],
    hostname: MOCK_CLIENTS[3]![1],
  },
  {
    id: 5,
    event_id: 105,
    title: 'Local admin account created',
    summary:
      'Account "svc_backup" was added to the local Administrators group outside the change window. ' +
      'No matching ticket found.',
    proposed_script: 'net localgroup Administrators svc_backup /delete',
    severity: 'medium',
    status: 'approved',
    created_at: minutesAgo(240),
    reviewed_at: minutesAgo(210),
    reviewed_by: 'awhitby',
    client_id: MOCK_CLIENTS[5]![0],
    hostname: MOCK_CLIENTS[5]![1],
  },
  {
    id: 6,
    event_id: 106,
    title: 'World-writable cron script',
    summary:
      'A cron job references /opt/scripts/backup.sh which is world-writable (0777). ' +
      'Low immediate risk but a privilege-escalation foothold.',
    proposed_script: 'chmod 750 /opt/scripts/backup.sh\nchown root:root /opt/scripts/backup.sh',
    severity: 'low',
    status: 'denied',
    created_at: minutesAgo(600),
    reviewed_at: minutesAgo(540),
    reviewed_by: 'awhitby',
    client_id: MOCK_CLIENTS[4]![0],
    hostname: MOCK_CLIENTS[4]![1],
  },
]

/**
 * Generated review history so the backlog and dashboard have ~2 weeks of data
 * to show in demo mode. Deterministic (seeded) so it doesn't jump on reload.
 */
function generateHistory(startId: number): Remediation[] {
  let seed = 7
  const rand = () => {
    seed = (seed * 16807) % 2147483647
    return (seed - 1) / 2147483646
  }
  const pick = <T,>(arr: T[]) => arr[Math.floor(rand() * arr.length)]!
  const windowsTitles = [
    'Suspicious child process of winword.exe',
    'Credential dumping via LSASS access',
    'Unsigned driver loaded',
    'Outbound connection to known C2 range',
    'Persistence via Run registry key',
    'Mass file rename (possible ransomware)',
    'Disabled Windows Defender real-time protection',
    'Port scan originating from endpoint',
    'Browser Extension Sideloaded',
  ]
  const linuxTitles = [
    'Sudo Invoked by an Unexpected User',
    'Unfamiliar Executable in a Startup Directory',
    'New SUID Binary in /tmp',
    'Service Configuration Changed',
    'Unexpected Listener on a Server',
    'User Added to the Deployment Group',
  ]
  const severities: Remediation['severity'][] = [
    'critical', 'high', 'high', 'medium', 'medium', 'medium', 'low', 'low',
  ]
  const reviewers = ['awhitby', 'amcewan', 'awhitby', 'jdoe']
  const out: Remediation[] = []
  for (let i = 0; i < 46; i++) {
    const createdMin = 60 * 12 + Math.floor(rand() * 60 * 24 * 13.5)
    const reviewDelay = 3 + Math.floor(rand() * rand() * 240)
    const severity = pick(severities)
    const approved = rand() < (severity === 'low' ? 0.55 : 0.8)
    const client = pick(MOCK_CLIENTS)
    const os = MOCK_ENDPOINTS.find((device) => device.client_id === client[0])?.os
    const titles = os?.startsWith('Windows') ? windowsTitles : linuxTitles
    out.push({
      id: startId + i,
      event_id: 200 + i,
      title: pick(titles),
      summary: 'The analyst reviewed the device evidence and recorded a decision.',
      proposed_script: null,
      severity,
      status: approved ? 'approved' : 'denied',
      created_at: minutesAgo(createdMin),
      reviewed_at: minutesAgo(createdMin - reviewDelay),
      reviewed_by: pick(reviewers),
      client_id: client[0],
      hostname: client[1],
    })
  }
  return out
}

const MOCK_ENDPOINTS: Omit<Endpoint, 'status' | 'os_type' | 'os_version'>[] = [
  {
    client_id: '11111111-1111-4111-8111-111111111111',
    hostname: 'DESKTOP-01',
    os: 'Windows 11',
    last_seen: minutesAgo(1),
    event_count: 212,
    events_24h: 18,
    pending_critical: 1,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(6),
  },
  {
    client_id: '22222222-2222-4222-8222-222222222222',
    hostname: 'FIN-LAPTOP-07',
    os: 'Windows 10',
    last_seen: minutesAgo(2),
    event_count: 98,
    events_24h: 9,
    pending_critical: 0,
    pending_high: 1,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(22),
  },
  {
    client_id: '33333333-3333-4333-8333-333333333333',
    hostname: 'web-prod-01',
    os: 'Ubuntu 24.04',
    last_seen: minutesAgo(0.5),
    event_count: 340,
    events_24h: 41,
    pending_critical: 0,
    pending_high: 1,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(48),
  },
  {
    client_id: '44444444-4444-4444-8444-444444444444',
    hostname: 'dev-ws-03',
    os: 'Fedora 41',
    last_seen: minutesAgo(3),
    event_count: 57,
    events_24h: 4,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 1,
    pending_low: 0,
    last_alert_at: minutesAgo(95),
  },
  {
    client_id: '55555555-5555-4555-8555-555555555555',
    hostname: 'db-prod-01',
    os: 'Debian 12',
    last_seen: minutesAgo(9),
    event_count: 120,
    events_24h: 2,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(600),
  },
  {
    client_id: '66666666-6666-4666-8666-666666666666',
    hostname: 'HR-DESKTOP-02',
    os: 'Windows 11',
    last_seen: minutesAgo(60 * 26),
    event_count: 33,
    events_24h: 0,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(60 * 50),
  },
  {
    client_id: '77777777-7777-4777-8777-777777777777',
    hostname: 'build-runner-02',
    os: 'Ubuntu 22.04',
    last_seen: minutesAgo(1),
    event_count: 410,
    events_24h: 27,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(240),
  },
  {
    client_id: '88888888-8888-4888-8888-888888888888',
    hostname: 'mkt-workstation-04',
    os: 'Ubuntu 24.04',
    last_seen: minutesAgo(4),
    event_count: 21,
    events_24h: 1,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: null,
  },
  // Disabled: retired machines that no longer get queries or fixes.
  {
    client_id: '99999999-9999-4999-8999-999999999999',
    hostname: 'old-kiosk-01',
    os: 'Windows 10',
    last_seen: minutesAgo(60 * 24 * 9),
    event_count: 64,
    events_24h: 0,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: minutesAgo(60 * 24 * 12),
  },
  {
    client_id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
    hostname: 'retired-nas-01',
    os: 'Debian 11',
    last_seen: minutesAgo(60 * 24 * 30),
    event_count: 15,
    events_24h: 0,
    pending_critical: 0,
    pending_high: 0,
    pending_medium: 0,
    pending_low: 0,
    last_alert_at: null,
  },
]

/** The demo clients that are disabled. */
const MOCK_DISABLED = new Set(['old-kiosk-01', 'retired-nas-01'])

function exampleScript(hostname: string | null) {
  const windows = MOCK_ENDPOINTS.some((device) => device.hostname === hostname && device.os?.startsWith('Windows'))
  return windows ? 'Write-Output "Inventory check complete"' : 'printf "Inventory check complete\\n"'
}

// Include each execution state in the history so every filter has a record.
const fixes = [...MOCK, ...generateHistory(MOCK.length + 1)].map((fix, index): Remediation => {
  const base = { ...fix, proposed_script: exampleScript(fix.hostname), execution_status: null }
  if (fix.status === 'pending_review') {
    return {
      ...base,
      judge_decision: index === 0 ? 'needs_review' : 'approve',
      judge_reason: index === 0
        ? 'Confirm the process belongs to the affected session before approving.'
        : 'The proposed script is limited to the affected device.',
    }
  }
  if (fix.status !== 'approved' || !fix.reviewed_at) return base
  const reviewed = Date.parse(fix.reviewed_at)
  const delivered_at = new Date(reviewed + 60_000).toISOString()
  const reported_at = new Date(reviewed + 80_000).toISOString()
  switch (index % 5) {
    case 0: return base
    case 1: return { ...base, execution_status: 'delivered', delivered_at }
    case 2: return { ...base, status: 'executed' }
    case 3: return {
      ...base, execution_status: 'succeeded', delivered_at, reported_at,
      exit_code: 0, stdout: 'Inventory check complete.\n', stderr: '',
    }
    default: return {
      ...base, execution_status: 'failed', delivered_at, reported_at,
      exit_code: 1, stdout: 'Checking device inventory…\n', stderr: 'Access denied while reading the inventory.\n',
    }
  }
})

const devices: Endpoint[] = MOCK_ENDPOINTS.map((device) => ({
  ...device,
  status: MOCK_DISABLED.has(device.hostname) ? 'disabled' : 'active',
  os_type: device.os?.startsWith('Windows') ? 'windows' : 'linux',
  os_version: device.os,
}))

const catalogs: Record<'linux' | 'windows', DefaultQuery[]> = {
  linux: [
    { name: 'processes', sql: 'SELECT pid, name, path FROM processes', description: 'Running processes and executable paths.', add_on_register: true },
    { name: 'cron_jobs', sql: 'SELECT command, path FROM crontab', description: 'Scheduled cron commands.', add_on_register: true },
    { name: 'services', sql: 'SELECT id, active_state FROM systemd_units', description: 'System services and their current state.', add_on_register: false },
    { name: 'listening_ports', sql: 'SELECT pid, port FROM listening_ports', description: 'Processes accepting connections.', add_on_register: false },
  ],
  windows: [
    { name: 'processes', sql: 'SELECT pid, name, path FROM processes', description: 'Running processes and executable paths.', add_on_register: true },
    { name: 'scheduled_tasks', sql: 'SELECT name, action, enabled FROM scheduled_tasks', description: 'Scheduled tasks and their configured actions.', add_on_register: true },
    { name: 'services', sql: 'SELECT name, path, status FROM services', description: 'Installed services and their current state.', add_on_register: false },
    { name: 'listening_ports', sql: 'SELECT pid, port FROM listening_ports', description: 'Processes accepting connections.', add_on_register: false },
  ],
}

let nextQueryId = 1
let nextFixId = fixes.length + 1
function newQuery(client_id: string, query_name: string, query: string, source: 'default' | 'custom', enabled = true): ClientQuery {
  const now = minutesAgo(0)
  return { query_id: nextQueryId++, client_id, query_name, query_configuration: { query, source }, enabled, version: 1, created_at: now, updated_at: now }
}
const clientQueries = devices.flatMap((device) => {
  if (device.hostname === 'retired-nas-01') return []
  const catalog = catalogs[device.os_type === 'windows' ? 'windows' : 'linux']
  return [
    ...catalog.slice(0, 3).map((query) => newQuery(device.client_id, query.name, query.sql, 'default', query.add_on_register)),
    newQuery(device.client_id, 'os_inventory', 'SELECT name, version FROM os_version', 'custom'),
  ]
})

const settings = { auto_approve: false, discord_notifications_enabled: true, discord_webhook_configured: true }

function getFix(id: number) {
  const fix = fixes.find((entry) => entry.id === id)
  if (!fix) throw new Error('The remediation could not be found.')
  return fix
}

function getDevice(id: string) {
  const device = devices.find((entry) => entry.client_id === id)
  if (!device) throw new Error('The device could not be found.')
  return device
}

function countPending(device: Endpoint, severity: string) {
  return fixes.filter((fix) => fix.client_id === device.client_id && fix.status === 'pending_review' && fix.severity === severity).length
}

/** Changes in demo mode stay in this tab and reset on a full page reload. */
export const demo = {
  inventory() {
    return {
      items: fixes.map((fix) => ({ ...fix })),
      endpoints: devices.map((device) => ({
        ...device,
        pending_critical: countPending(device, 'critical'),
        pending_high: countPending(device, 'high'),
        pending_medium: countPending(device, 'medium'),
        pending_low: countPending(device, 'low'),
      })),
    }
  },
  getFix(id: number) {
    return { ...getFix(id) }
  },
  editScript(id: number, proposed_script: string) {
    const fix = getFix(id)
    if (fix.status !== 'pending_review') throw new Error('Only scripts awaiting review can be edited.')
    fix.proposed_script = proposed_script
    return { ...fix }
  },
  review(id: number, action: 'approve' | 'deny', reviewed_by: string) {
    const fix = getFix(id)
    if (fix.status !== 'pending_review') throw new Error('This remediation has already been reviewed.')
    if (action === 'approve' && !fix.proposed_script?.trim()) throw new Error('Add a script before approving.')
    fix.status = action === 'approve' ? 'approved' : 'denied'
    fix.reviewed_at = minutesAgo(0)
    fix.reviewed_by = reviewed_by
    return { ...fix }
  },
  addFix(body: NewRemediation) {
    const device = getDevice(body.client_id)
    const id = nextFixId++
    const now = minutesAgo(0)
    fixes.unshift({
      ...body, id, event_id: 1000 + id, hostname: device.hostname, status: 'pending_review',
      created_at: now, reviewed_at: null, reviewed_by: null, execution_status: null,
    })
    device.last_alert_at = now
    return { id }
  },
  catalog(os: 'linux' | 'windows') {
    return catalogs[os]
  },
  queries(clientId: string) {
    return clientQueries.filter((query) => query.client_id === clientId)
  },
  addQuery(clientId: string, name: string, sql: string, source: 'default' | 'custom') {
    if (clientQueries.some((query) => query.client_id === clientId && query.query_name === name)) {
      throw new Error('This device already has a query with that name.')
    }
    const query = newQuery(clientId, name, sql, source)
    clientQueries.push(query)
    return query
  },
  updateQuery(id: number, name: string, sql: string, enabled: boolean) {
    const index = clientQueries.findIndex((query) => query.query_id === id)
    const current = clientQueries[index]
    if (!current) throw new Error('The query could not be found.')
    const edited = current.query_name !== name || current.query_configuration.query !== sql
    const query: ClientQuery = {
      ...current, query_name: name, enabled, version: current.version + 1, updated_at: minutesAgo(0),
      query_configuration: { query: sql, source: edited ? 'custom' : current.query_configuration.source },
    }
    clientQueries[index] = query
    return query
  },
  removeQuery(id: number) {
    const index = clientQueries.findIndex((query) => query.query_id === id)
    if (index !== -1) clientQueries.splice(index, 1)
  },
  setClientStatus(client_id: string, action: 'enable' | 'disable') {
    const device = getDevice(client_id)
    device.status = action === 'enable' ? 'active' : 'disabled'
    return { client_id, status: device.status }
  },
  settings: () => ({ ...settings }),
  setNotifications(on: boolean) {
    settings.discord_notifications_enabled = on
    return { ...settings }
  },
  setAutoApprove(on: boolean) {
    settings.auto_approve = on
    return on
  },
  usage(days: number): UsageSummary {
    const rows = [
      { purpose: 'triage', model: 'jev-latest', calls: 82 * days, input_tokens: 29000 * days, output_tokens: 5100 * days, cost_usd: .35 * days },
      { purpose: 'fix', model: 'gpt-6.1-sol', calls: 3 * days, input_tokens: 6200 * days, output_tokens: 2300 * days, cost_usd: .28 * days },
      { purpose: 'judge', model: 'gpt-6.1-sol', calls: 3 * days, input_tokens: 3700 * days, output_tokens: 900 * days, cost_usd: .09 * days },
    ]
    return {
      days, rows, total_cost_usd: rows.reduce((sum, row) => sum + row.cost_usd, 0),
      per_fix_usd: .37 / 3, triage_per_client_hour_usd: .35 / (devices.length * 24),
    }
  },
}
