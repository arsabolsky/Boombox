export type Severity = 'critical' | 'high' | 'medium' | 'low'
export type Status = 'pending_review' | 'approved' | 'denied' | 'executed'
export type ExecutionStatus = 'delivered' | 'succeeded' | 'failed'

export interface Remediation {
  id: number
  event_id: number
  title: string
  summary: string | null
  proposed_script: string | null
  severity: Severity | string
  status: Status | string
  created_at: string | null
  reviewed_at: string | null
  reviewed_by: string | null
  /** The client this alert came from, joined from the clients table. */
  client_id: string | null
  hostname: string | null
  /** The LLM judge's verdict on an AI-written fix (missing on hand-written ones). */
  judge_decision?: 'approve' | 'needs_review' | null
  judge_reason?: string | null
  /** Optional for servers that predate execution feedback. */
  execution_status?: ExecutionStatus | null
  delivered_at?: string | null
  reported_at?: string | null
  exit_code?: number | null
  stdout?: string | null
  stderr?: string | null
}

/** A monitored client host, with counts used to judge its health. */
export interface Endpoint {
  client_id: string
  hostname: string
  /** OS and version together, e.g. "linux Ubuntu 24.04.1 LTS". */
  os: string | null
  /** The kind of client: "linux" or "windows". */
  os_type: 'linux' | 'windows' | string | null
  os_version: string | null
  last_seen: string | null
  /** Disabled clients get a 403 on every request, so they run no new queries or fixes. */
  status: 'active' | 'disabled'
  event_count: number
  events_24h: number
  pending_critical: number
  pending_high: number
  pending_medium: number
  pending_low: number
  last_alert_at: string | null
}
/** A ready-made query for one OS, offered in the "Add query" menu. */
export interface DefaultQuery {
  name: string
  sql: string
  description: string
  /** Every new client gets this one. */
  add_on_register: boolean
}

/** One of a client's osquery queries. It runs them every poll while they're turned on. */
export interface ClientQuery {
  query_id: number
  client_id: string
  query_name: string
  /** The osquery SQL is in `query`; `source` says whether it came from the defaults. */
  query_configuration: { query?: string; source?: 'default' | 'custom'; track_changes?: boolean; comparison_keys?: string[]; [key: string]: unknown }
  enabled: boolean
  /** Goes up by 1 every time the query is changed. */
  version: number
  created_at: string
  updated_at: string
}

/** A fix script a person writes on the dashboard (POST /api/v1/remediations). */
export interface NewRemediation {
  client_id: string
  title: string
  severity: Severity
  summary: string | null
  proposed_script: string
  created_by: string
}

/** AI calls and their estimated cost (GET /api/v1/usage). */
export interface UsageSummary {
  days: number
  total_cost_usd: number
  /** OpenAI writing one fix + the judge grading it. */
  per_fix_usd: number | null
  /** Jev triage for one client during an hour it was running. */
  triage_per_client_hour_usd: number | null
  rows: {
    purpose: 'triage' | 'fix' | 'judge' | string
    model: string
    calls: number
    input_tokens: number
    output_tokens: number
    cost_usd: number
  }[]
}

export type QueryRow = Record<string, unknown>
export type QueryAnalysisStatus = 'pending' | 'completed' | 'failed' | 'unavailable'

export interface QueryReportSummary {
  id: number
  received_at: string
  triage_status: QueryAnalysisStatus
  query_summary: { name: string; row_count: number; failed: boolean }[]
}

export interface QueryReport extends Omit<QueryReportSummary, 'query_summary'> {
  results: { name: string; rows?: QueryRow[]; error?: string | null }[]
}

export interface QueryChange {
  id: number
  query_name: string
  previous_report_id: number
  current_report_id: number
  comparison_keys: string[]
  received_at: string
}

export interface QueryHistory {
  reports: QueryReportSummary[]
  changes: QueryChange[]
  next_before: number | null
}
