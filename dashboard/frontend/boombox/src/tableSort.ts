import { ref } from 'vue'

type Direction = 'ascending' | 'descending'
type SortValue = string | number | null | undefined

function compare(a: SortValue, b: SortValue, direction: Direction) {
  if (a == null) return b == null ? 0 : 1
  if (b == null) return -1
  const order = typeof a === 'number' && typeof b === 'number'
    ? a - b
    : String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' })
  return direction === 'ascending' ? order : -order
}

export function useTableSort<K extends string>(column: K, direction: Direction = 'ascending') {
  const key = ref<K>(column)
  const order = ref(direction)

  function change(next: K, initial: Direction = 'ascending') {
    order.value = key.value === next
      ? order.value === 'ascending' ? 'descending' : 'ascending'
      : initial
    key.value = next
  }

  function directionFor(column: K) {
    return key.value === column ? order.value : undefined
  }

  function sort<T>(rows: readonly T[], value: (row: T, column: K) => SortValue) {
    const column = key.value
    const direction = order.value
    return [...rows].sort((a, b) => compare(value(a, column), value(b, column), direction))
  }

  return { change, directionFor, sort }
}

export function sortTime(value: string | null | undefined) {
  const time = Date.parse(value ?? '')
  return Number.isFinite(time) ? time : null
}

export function matchesSearch(query: string, ...values: SortValue[]) {
  const term = query.trim().toLowerCase()
  return !term || values.some((value) => String(value ?? '').toLowerCase().includes(term))
}
