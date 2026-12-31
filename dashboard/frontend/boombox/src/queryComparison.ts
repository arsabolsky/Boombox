import type { QueryRow } from './types'

type ComparedRow = {
  previous?: QueryRow
  current?: QueryRow
  label: 'No Longer Returned' | 'Newly Returned' | 'Values Changed' | 'Unchanged'
}

export function cellText(value: unknown): string {
  if (value == null) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical)
  if (value !== null && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical((value as QueryRow)[key])]))
  }
  return value
}

function groupRows(rows: QueryRow[], key: (row: QueryRow) => string | undefined) {
  const groups = new Map<string, QueryRow[]>()
  for (const row of rows) {
    const id = key(row)
    if (id === undefined) continue
    const group = groups.get(id)
    if (group) group.push(row)
    else groups.set(id, [row])
  }
  return groups
}

export function compareQueryRows(previous: QueryRow[], current: QueryRow[], columns: string[] = []): ComparedRow[] {
  const fullKey = (row: QueryRow) => JSON.stringify(canonical(row))
  const identity = (row: QueryRow) => columns.length && columns.every((column) => row[column] != null)
    ? JSON.stringify(columns.map((column) => canonical(row[column]))) : undefined
  const after = groupRows(current, fullKey)
  const priorIds = groupRows(previous, identity)
  const nextIds = groupRows(current, identity)
  const changes: ComparedRow[] = []
  const unchanged: ComparedRow[] = []
  const unmatched: QueryRow[] = []

  for (const row of previous) {
    const key = fullKey(row)
    const match = after.get(key)?.shift()
    if (match) unchanged.push({ previous: row, current: match, label: 'Unchanged' })
    else unmatched.push(row)
  }

  for (const row of unmatched) {
    const id = identity(row)
    const next = id === undefined ? undefined : nextIds.get(id)
    const candidate = next?.[0]
    if (id !== undefined && priorIds.get(id)?.length === 1 && next?.length === 1 && candidate) {
      const replacement = after.get(fullKey(candidate))?.shift()
      if (replacement) {
        changes.push({ previous: row, current: replacement, label: 'Values Changed' })
        continue
      }
    }
    changes.push({ previous: row, label: 'No Longer Returned' })
  }
  for (const rows of after.values()) {
    for (const row of rows) changes.push({ current: row, label: 'Newly Returned' })
  }
  return [...changes, ...unchanged]
}
