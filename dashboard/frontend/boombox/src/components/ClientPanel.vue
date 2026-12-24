<script setup lang="ts">
/**
 * One client, opened from the Clients page:
 *   - Disable it (it stops getting queries and fixes) or enable it again.
 *   - Queries: every osquery query this client runs. Turn them on or off, edit, remove,
 *     or add one from the defaults for its OS or a custom one.
 *   - Custom remediation script: a script a person writes, which goes into the Review queue
 *     like the AI's.
 */
import { computed, reactive, ref, watch } from 'vue'
import type { ClientQuery, DefaultQuery, Endpoint, Severity } from '../types'
import {
  createClientQuery,
  deleteClientQuery,
  listClientQueries,
  listDefaultQueries,
  setClientStatus,
  updateClientQuery,
} from '../api'
import { addRemediation, load, store } from '../store'
import { fullTime, timeAgo } from '../time'

const props = defineProps<{ client: Endpoint | null }>()
const panel = ref<HTMLElement | null>(null)
const emit = defineEmits<{ (e: 'close'): void }>()

const TYPE_LABEL: Record<string, string> = { linux: 'Linux', windows: 'Windows' }
const isWindows = computed(() => props.client?.os_type === 'windows')

function message(e: unknown) {
  return e instanceof Error ? e.message : String(e)
}

// ----- Disable / enable the client ------------------------------------

const clientBusy = ref(false)
const clientError = ref<string | null>(null)

async function toggleDisabled() {
  if (!props.client) return
  clientBusy.value = true
  clientError.value = null
  try {
    await setClientStatus(props.client.client_id, props.client.status === 'disabled' ? 'enable' : 'disable')
    await load()
  } catch (e) {
    clientError.value = message(e)
  } finally {
    clientBusy.value = false
  }
}

// ----- Queries -----------------------------------------------------------------

const queries = ref<ClientQuery[]>([])
const defaults = ref<DefaultQuery[]>([])
const queriesLoading = ref(false)
const queriesError = ref<string | null>(null)

const editingId = ref<number | null>(null) // the query being edited
const draftSql = ref('')
const draftName = ref('')
const savingId = ref<number | null>(null)
const removingId = ref<number | null>(null) // the query asking "Remove?"

const CUSTOM = '__custom__'
const add = reactive({ open: false, choice: '', name: '', sql: '', saving: false, error: '' })

const taken = computed(() => new Set(queries.value.map((q) => q.query_name)))
const chosenDefault = computed(() => defaults.value.find((d) => d.name === add.choice) ?? null)
const canAdd = computed(() => {
  if (add.saving || !add.choice) return false
  if (add.choice === CUSTOM) return add.name.trim() !== '' && add.sql.trim() !== '' && !taken.value.has(add.name.trim())
  return true
})

async function loadQueries() {
  const client = props.client
  if (!client) return
  queriesLoading.value = true
  queriesError.value = null
  try {
    const type = client.os_type === 'windows' ? 'windows' : 'linux'
    const [mine, catalog] = await Promise.all([listClientQueries(client.client_id), listDefaultQueries(type)])
    queries.value = mine
    defaults.value = client.os_type === 'linux' || client.os_type === 'windows' ? catalog : []
  } catch (e) {
    queriesError.value = message(e)
    queries.value = []
  } finally {
    queriesLoading.value = false
  }
}

function startEdit(q: ClientQuery) {
  removingId.value = null
  editingId.value = q.query_id
  draftSql.value = q.query_configuration.query ?? ''
  draftName.value = q.query_name
}

async function saveQuery(q: ClientQuery, sql: string, enabled: boolean, name = q.query_name) {
  savingId.value = q.query_id
  queriesError.value = null
  try {
    const updated = await updateClientQuery(q, sql, enabled, name)
    queries.value = queries.value.map((x) => (x.query_id === q.query_id ? updated : x))
    editingId.value = null
  } catch (e) {
    queriesError.value = message(e)
  } finally {
    savingId.value = null
  }
}

async function removeQuery(q: ClientQuery) {
  savingId.value = q.query_id
  queriesError.value = null
  try {
    await deleteClientQuery(q.query_id)
    queries.value = queries.value.filter((x) => x.query_id !== q.query_id)
    removingId.value = null
  } catch (e) {
    queriesError.value = message(e)
  } finally {
    savingId.value = null
  }
}

async function addQuery() {
  if (!props.client || !canAdd.value) return
  add.saving = true
  add.error = ''
  try {
    if (add.choice === CUSTOM) {
      await createClientQuery(props.client.client_id, add.name.trim(), add.sql.trim(), 'custom')
    } else if (chosenDefault.value) {
      await createClientQuery(props.client.client_id, chosenDefault.value.name, chosenDefault.value.sql, 'default')
    }
    Object.assign(add, { open: false, choice: '', name: '', sql: '' })
    await loadQueries()
  } catch (e) {
    add.error = message(e)
  } finally {
    add.saving = false
  }
}

// ----- Editing: a changed default becomes a custom query with its own name, so the
// default can be added back. If its name wasn't changed, "_custom" is added to it.

const isDefault = (q: ClientQuery) => q.query_configuration.source === 'default'

/** `base`, or `base2`, `base3`, ... if this client already has a query with that name. */
function freeName(base: string) {
  if (!taken.value.has(base)) return base
  let n = 2
  while (taken.value.has(`${base}${n}`)) n++
  return `${base}${n}`
}

/** The name an edit will be saved under. */
function nameForEdit(q: ClientQuery) {
  const name = draftName.value.trim()
  const sqlChanged = draftSql.value.trim() !== (q.query_configuration.query ?? '')
  return isDefault(q) && sqlChanged && name === q.query_name ? freeName(`${q.query_name}_custom`) : name
}

/** Another query of this client already has the typed name. */
const nameTaken = (q: ClientQuery) => draftName.value.trim() !== q.query_name && taken.value.has(draftName.value.trim())

function saveEdit(q: ClientQuery) {
  saveQuery(q, draftSql.value.trim(), q.enabled, nameForEdit(q))
}

const sourceOf = (q: ClientQuery) => (q.query_configuration.source === 'default' ? 'Default' : 'Custom')
// Only an unedited default query gets the catalog's description.
const descriptionOf = (q: ClientQuery) =>
  q.query_configuration.source === 'default' ? defaults.value.find((d) => d.name === q.query_name)?.description : undefined

// ----- Custom remediation script -----------------------------------------------

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low']
const fix = reactive({
  open: false,
  title: '',
  severity: 'medium' as Severity,
  summary: '',
  script: '',
  saving: false,
  error: '',
  savedId: null as number | null,
})

const scriptPlaceholder = computed(() =>
  isWindows.value
    ? '# PowerShell, runs on the client as the Boombox service\nStop-Process -Name evil -Force'
    : '#!/usr/bin/env bash\n# runs on the client as the Boombox service\npkill -f evil',
)

const canAddFix = computed(() => fix.title.trim() !== '' && fix.script.trim() !== '' && !fix.saving)

async function addFix() {
  if (!props.client) return
  fix.saving = true
  fix.error = ''
  try {
    fix.savedId = await addRemediation({
      client_id: props.client.client_id,
      title: fix.title.trim(),
      severity: fix.severity,
      summary: fix.summary.trim() || null,
      proposed_script: fix.script,
    })
    Object.assign(fix, { open: false, title: '', severity: 'medium', summary: '', script: '' })
  } catch (e) {
    fix.error = message(e)
  } finally {
    fix.saving = false
  }
}

// ----- Switching clients -------------------------------------------------------

watch(
  () => props.client?.client_id,
  () => {
    editingId.value = null
    removingId.value = null
    clientError.value = null
    Object.assign(add, { open: false, choice: '', name: '', sql: '', error: '' })
    Object.assign(fix, { open: false, title: '', severity: 'medium', summary: '', script: '', error: '', savedId: null })
    queries.value = []
    defaults.value = []
    panel.value?.scrollTo({ top: 0 })
    loadQueries()
  },
  { immediate: true },
)
</script>

<template>
  <aside ref="panel" class="detail">
    <template v-if="client">
      <!-- The client -->
      <header>
        <div class="head-top">
          <span class="type" :class="`type--${client.os_type}`">{{ TYPE_LABEL[client.os_type ?? ''] ?? 'Unknown type' }}</span>
          <span v-if="client.status === 'disabled'" class="tag tag--off">Disabled</span>
          <button class="icon-btn" title="Close" @click="emit('close')">✕</button>
        </div>
        <h2 class="title mono">{{ client.hostname }}</h2>
        <div class="meta">
          <span>{{ client.os_version || 'Unknown version' }}</span>
          <span>·</span>
          <span :title="fullTime(client.last_seen)">last seen {{ client.last_seen ? timeAgo(client.last_seen) : 'never' }}</span>
        </div>
        <div class="client-id mono">{{ client.client_id }}</div>

        <div class="client-actions">
          <button class="btn btn--ghost" :disabled="clientBusy || store.usingMock" @click="toggleDisabled">
            {{ client.status === 'disabled' ? 'Enable client' : 'Disable client' }}
          </button>
        </div>
        <p v-if="client.status === 'disabled'" class="note">
          Disabled: it gets a "client disabled" answer on every request, so it runs no new queries
          or fixes. Its history stays, and it's listed at the bottom.
        </p>
        <p v-if="clientError" class="error">{{ clientError }}</p>
      </header>

      <p v-if="store.usingMock" class="note">Demo data: managing clients needs the Boombox API.</p>

      <!-- Queries -->
      <section>
        <div class="section-row">
          <h3 class="label">Queries <span class="count">{{ queries.filter((q) => q.enabled).length }} on</span></h3>
          <button v-if="!add.open" class="link-btn" :disabled="store.usingMock" @click="add.open = true">
            + Add query
          </button>
        </div>
        <p class="hint">
          The osquery queries this client runs every time it polls. Only the ones turned on are
          sent.
        </p>

        <form v-if="add.open" class="card form" @submit.prevent="addQuery">
          <label>
            Query
            <select v-model="add.choice" class="input">
              <option value="" disabled>Choose a query…</option>
              <optgroup v-if="defaults.length" :label="`Defaults for ${TYPE_LABEL[client.os_type ?? ''] ?? 'this OS'}`">
                <option v-for="d in defaults" :key="d.name" :value="d.name" :disabled="taken.has(d.name)">
                  {{ d.name }}{{ taken.has(d.name) ? ' (already added)' : '' }}
                </option>
              </optgroup>
              <option :value="CUSTOM">Custom query…</option>
            </select>
          </label>

          <template v-if="chosenDefault">
            <p class="desc">{{ chosenDefault.description }}</p>
            <pre class="code-block"><code>{{ chosenDefault.sql }}</code></pre>
          </template>

          <template v-if="add.choice === CUSTOM">
            <label>
              Name (sent back with the results)
              <input v-model="add.name" class="input mono" placeholder="open_files" />
            </label>
            <p v-if="taken.has(add.name.trim())" class="error">This client already has a query with that name.</p>
            <label>
              osquery SQL (test it first with <code>osqueryi --json "&lt;sql&gt;"</code>)
              <textarea
                v-model="add.sql"
                class="input code"
                rows="3"
                spellcheck="false"
                placeholder="SELECT pid, path FROM process_open_files"
              />
            </label>
          </template>

          <p v-if="add.error" class="error">{{ add.error }}</p>
          <div class="form-actions">
            <button type="button" class="btn btn--ghost" @click="add.open = false">Cancel</button>
            <button type="submit" class="btn btn--primary" :disabled="!canAdd">
              {{ add.saving ? 'Adding…' : 'Add query' }}
            </button>
          </div>
        </form>

        <p v-if="queriesError" class="error">{{ queriesError }}</p>
        <p v-if="queriesLoading" class="hint">Loading queries…</p>
        <p v-else-if="!queries.length && !queriesError && !store.usingMock" class="empty">
          No queries: this client has nothing to run. Add one above.
        </p>

        <div v-for="q in queries" :key="q.query_id" class="card query" :class="{ 'query--off': !q.enabled }">
          <div class="query__top">
            <span class="query__name mono">{{ q.query_name }}</span>
            <span class="tag" :class="q.enabled ? 'tag--on' : 'tag--off'">{{ q.enabled ? 'On' : 'Off' }}</span>
            <span class="tag tag--source">{{ sourceOf(q) }}</span>
            <span class="query__ver" :title="`Last changed ${fullTime(q.updated_at)}`">v{{ q.version }}</span>
          </div>
          <p v-if="descriptionOf(q)" class="desc">{{ descriptionOf(q) }}</p>

          <form v-if="editingId === q.query_id" class="form edit-form" @submit.prevent="saveEdit(q)">
            <label>
              Name
              <input v-model="draftName" class="input mono" spellcheck="false" />
            </label>
            <p v-if="nameTaken(q)" class="error">This client already has a query with that name.</p>
            <label>
              osquery SQL
              <textarea v-model="draftSql" class="input code" rows="3" spellcheck="false" />
            </label>
            <p v-if="isDefault(q)" class="hint">
              Changing a default makes it a custom query.
              <template v-if="nameForEdit(q) !== q.query_name">
                It will be saved as <code>{{ nameForEdit(q) }}</code>, so the default
                <code>{{ q.query_name }}</code> can be added back.
              </template>
              <template v-if="['processes', 'network_connections'].includes(q.query_name) && nameForEdit(q) !== q.query_name">
                The AI uses the query named <code>{{ q.query_name }}</code> for context, so add the
                default back too.
              </template>
            </p>
            <div class="form-actions">
              <button type="button" class="btn btn--ghost" @click="editingId = null">Cancel</button>
              <button
                type="submit"
                class="btn btn--primary"
                :disabled="!draftSql.trim() || !draftName.trim() || nameTaken(q) || savingId === q.query_id"
              >
                {{ savingId === q.query_id ? 'Saving…' : 'Save' }}
              </button>
            </div>
          </form>
          <template v-else>
            <pre class="code-block"><code>{{ q.query_configuration.query || '(no SQL)' }}</code></pre>
            <div v-if="removingId === q.query_id" class="query__actions">
              <span class="confirm-inline">Remove this query?</span>
              <button class="link-btn link-btn--danger" :disabled="savingId === q.query_id" @click="removeQuery(q)">
                Remove
              </button>
              <button class="link-btn" @click="removingId = null">Keep</button>
            </div>
            <div v-else class="query__actions">
              <button
                class="link-btn"
                :disabled="savingId === q.query_id"
                @click="saveQuery(q, q.query_configuration.query ?? '', !q.enabled)"
              >
                {{ q.enabled ? 'Turn off' : 'Turn on' }}
              </button>
              <button class="link-btn" :disabled="savingId === q.query_id" @click="startEdit(q)">Edit</button>
              <button class="link-btn link-btn--danger" :disabled="savingId === q.query_id" @click="removingId = q.query_id">
                Remove
              </button>
            </div>
          </template>
        </div>
      </section>

      <!-- Custom remediation script -->
      <section>
        <div class="section-row">
          <h3 class="label">Custom remediation script</h3>
          <button v-if="!fix.open" class="link-btn" :disabled="store.usingMock" @click="fix.open = true">
            + New script
          </button>
        </div>
        <p class="hint">
          Write your own {{ isWindows ? 'PowerShell' : 'bash' }} remediation script for this client instead of waiting
          for the AI. It goes into the Review queue like the AI's fixes, and runs on the client's next poll
          once someone approves it.
        </p>
        <p v-if="fix.savedId !== null && !fix.open" class="success">
          Fix #{{ fix.savedId }} is waiting for review. <a href="#/review">Open the Review queue</a>
        </p>

        <form v-if="fix.open" class="card form" @submit.prevent="addFix">
          <label>
            Title
            <input v-model="fix.title" class="input" placeholder="Remove the SystemUpdater task" required />
          </label>
          <label>
            Severity
            <select v-model="fix.severity" class="input">
              <option v-for="s in SEVERITIES" :key="s" :value="s">{{ s }}</option>
            </select>
          </label>
          <label>
            Why (shown to the reviewer)
            <textarea v-model="fix.summary" class="input" rows="2" placeholder="What you saw and what the script does" />
          </label>
          <label>
            Script
            <textarea
              v-model="fix.script"
              class="input code"
              rows="6"
              spellcheck="false"
              :placeholder="scriptPlaceholder"
              required
            />
          </label>
          <p v-if="fix.error" class="error">{{ fix.error }}</p>
          <div class="form-actions">
            <button type="button" class="btn btn--ghost" @click="fix.open = false">Cancel</button>
            <button type="submit" class="btn btn--primary" :disabled="!canAddFix">
              {{ fix.saving ? 'Saving…' : 'Send to review' }}
            </button>
          </div>
        </form>
      </section>
    </template>

    <div v-else class="placeholder">
      <div class="placeholder__icon">🖥️</div>
      <p>Select a client to manage its queries, disable it, or write a custom remediation script.</p>
    </div>
  </aside>
</template>

<style scoped>
.detail {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  position: sticky;
  top: 20px;
  max-height: calc(100vh - 40px);
  overflow-y: auto;
}
.head-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.title {
  font-size: 1.15rem;
  margin: 10px 0 0;
}
.icon-btn {
  margin-left: auto;
  background: transparent;
  border: 1px solid var(--border);
  color: var(--muted);
  border-radius: 6px;
  width: 28px;
  height: 28px;
  cursor: pointer;
  font-size: 0.8rem;
}
.icon-btn:hover {
  color: var(--text);
  border-color: var(--muted);
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 0.8rem;
  color: var(--muted);
  margin-top: 6px;
}
.client-id {
  font-size: 0.74rem;
  color: var(--muted);
  margin-top: 2px;
}
.client-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}
.type {
  display: inline-block;
  font-size: 0.72rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid var(--border);
  color: var(--muted);
}
.type--linux {
  color: var(--type-linux);
  border-color: color-mix(in srgb, var(--type-linux) 40%, transparent);
}
.type--windows {
  color: var(--type-windows);
  border-color: color-mix(in srgb, var(--type-windows) 40%, transparent);
}
.section-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.label {
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
  margin: 0;
  font-weight: 600;
}
.count {
  text-transform: none;
  letter-spacing: 0;
  font-weight: 500;
  margin-left: 6px;
}
.hint,
.empty {
  font-size: 0.78rem;
  color: var(--muted);
  margin: 6px 0 10px;
  line-height: 1.45;
}
.desc {
  font-size: 0.78rem;
  color: var(--muted);
  margin: 6px 0 0;
  line-height: 1.45;
}
label code,
.hint code {
  font-family: var(--mono);
  font-size: 0.74rem;
}
.note {
  margin: 10px 0 0;
  font-size: 0.8rem;
  color: var(--status-pending);
  line-height: 1.45;
}
.error {
  margin: 8px 0 0;
  font-size: 0.8rem;
  color: var(--status-denied);
}
.success {
  margin: 0 0 10px;
  font-size: 0.82rem;
  color: var(--status-approved);
}
.success a {
  color: var(--accent);
}
.card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 10px;
  background: color-mix(in srgb, var(--border) 18%, transparent);
}
.confirm-inline {
  font-size: 0.8rem;
  color: var(--status-denied);
}
.form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.edit-form {
  margin-top: 8px;
}
.form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 0.78rem;
  color: var(--muted);
}
.input {
  background: var(--code-bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text);
  font: inherit;
  font-size: 0.85rem;
  padding: 8px 10px;
  width: 100%;
  box-sizing: border-box;
}
.input:focus {
  outline: none;
  border-color: var(--accent);
}
textarea.input {
  resize: vertical;
}
.code,
.code-block {
  font-family: var(--mono);
  font-size: 0.8rem;
  line-height: 1.5;
  color: var(--code-text);
}
.code-block {
  background: var(--code-bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  margin: 8px 0;
  white-space: pre-wrap;
  word-break: break-word;
}
.query--off .code-block,
.query--off .desc {
  opacity: 0.55;
}
.query__top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.query__name {
  font-weight: 600;
  font-size: 0.88rem;
}
.query__ver {
  margin-left: auto;
  font-size: 0.72rem;
  color: var(--muted);
  font-family: var(--mono);
}
.query__actions {
  display: flex;
  align-items: center;
  gap: 14px;
}
.tag {
  font-size: 0.68rem;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 999px;
  border: 1px solid;
}
.tag--on {
  color: var(--status-approved);
  border-color: color-mix(in srgb, var(--status-approved) 45%, transparent);
}
.tag--off {
  color: var(--muted);
  border-color: var(--border);
}
.tag--source {
  color: var(--muted);
  border-color: var(--border);
  font-weight: 500;
}
.form-actions {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
  margin-top: 6px;
}
.btn {
  padding: 7px 14px;
  border-radius: 8px;
  font: inherit;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
}
.btn:disabled {
  opacity: 0.5;
  cursor: default;
}
.btn--primary {
  background: var(--accent);
  color: var(--on-accent);
}
.btn--ghost {
  background: transparent;
  border-color: var(--border);
  color: var(--text);
}
.link-btn {
  background: none;
  border: none;
  color: var(--accent);
  cursor: pointer;
  font: inherit;
  font-size: 0.8rem;
  padding: 0;
}
.link-btn--danger {
  color: var(--status-denied);
}
.link-btn:hover:not(:disabled) {
  text-decoration: underline;
}
.link-btn:disabled {
  opacity: 0.45;
  cursor: default;
}
.mono {
  font-family: var(--mono);
}
.placeholder {
  text-align: center;
  color: var(--muted);
  padding: 60px 20px;
}
.placeholder__icon {
  font-size: 2.4rem;
  margin-bottom: 12px;
}
</style>
