import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

/** Keep panel selection and focus behavior the same across the dashboard lists. */
export function useInspector<T extends string | number>(panelId: string) {
  const selectedId = ref<T | null>(null)
  let trigger: HTMLElement | null = null

  async function select(id: T, event?: MouseEvent) {
    trigger = event?.currentTarget instanceof HTMLElement ? event.currentTarget : null
    selectedId.value = id
    await nextTick()

    const panel = document.getElementById(panelId)
    if (!panel) return
    const { top } = panel.getBoundingClientRect()
    const panelIsVisible = top >= 0 && top < window.innerHeight - 100
    panel.focus({ preventScroll: panelIsVisible })
  }

  async function close() {
    selectedId.value = null
    await nextTick()
    if (trigger?.isConnected) {
      trigger.focus()
    } else {
      document.getElementById(`${panelId}-list`)?.focus()
    }
    trigger = null
  }

  return { selectedId, select, close }
}

/** Open the remediation named in a dashboard link once its list has loaded. */
export function openLinkedFix(ids: () => number[], select: (id: number) => void) {
  function readLinkedId() {
    const query = window.location.hash.split('?')[1]
    const id = Number(new URLSearchParams(query).get('fix'))
    return Number.isSafeInteger(id) && id > 0 ? id : null
  }
  const linkedId = ref(readLinkedId())
  const onHashChange = () => { linkedId.value = readLinkedId() }
  onMounted(() => window.addEventListener('hashchange', onHashChange))
  onBeforeUnmount(() => window.removeEventListener('hashchange', onHashChange))

  let openedId: number | null = null
  watch([linkedId, ids], ([id, availableIds]) => {
    if (id === null) openedId = null
    else if (id !== openedId && availableIds.includes(id)) {
      openedId = id
      select(id)
    }
  }, { immediate: true })
}
