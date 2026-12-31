# Boombox: maintainer and coding-agent guide

Boombox is a student proof-of-concept EDR. Linux and Windows Go clients run osquery and
exchange results, queries, and approved remediation scripts with a Python FastAPI server.
The Vue dashboard uses that same API to review remediations. AI triage and remediation run
in the API. Read [README.md](README.md) for setup and [docs/WRITEUP.md](docs/WRITEUP.md)
for design history and architecture. Some older write-up sections describe earlier layouts;
check the current tree and API when details matter.

## Where things live

- `server/api/` – the FastAPI service. `ai.py` selects the AI provider; triage, analysis,
  remediation, and usage code are organized in their respective modules. AI usage records
  are stored in SQLite at `~/.boombox/ai-costs.db`.
- `server/database/` – PostgreSQL schema and database-related material.
- `dashboard/frontend/boombox/` – Vue 3 dashboard using TypeScript and Vite.
- `client/` – Linux and Windows Go endpoint clients. The Windows folder is
  `client/windows/` on newer branches and `client/windows-client/` on older ones.
- `demo/` – demo scripts; `compose.yaml` – local service setup.

## Working rules

- Keep changes small and focused. Use short functions, plain code, and few abstractions;
  avoid broad rewrites of teammates' work.
- Do not modify either endpoint client unless the user explicitly changes this rule.
  For client-facing work, make the server API contract clear first so
  client contributors such as Kade can implement against it. Describe the actual request,
  response, authentication, and behavior supported by the current API. Do not claim that a
  client supports a route, protocol, or behavior unless its code does.
- When behavior or an API contract changes, update the relevant API documentation or project
  docs in the same focused change. Keep examples consistent with the implementation.
- Never add or print secrets, tokens, or keys. Keep `.env` and credentials out of commits.
- Keep chat exports, slides, notes, reports, and other context material out of the repo.
- Do not download or run untrusted binaries or malware samples.
- Do not commit, push, open, or merge pull requests unless asked. Never add AI attribution
  to commits or pull requests.
- Ask before running tests or checks that add clients or fixes to a running dashboard, or
  that spend AI credits.

## Branch and code names

- Work on a branch and bring changes into `main` through a pull request. Name branches
  `feat/query-history`, `fix/report-status`, or `docs/dashboard-guide`. Use lowercase words
  separated by hyphens after the prefix. Keep dashboard redesign and UI standardization
  together on a dedicated branch, separate from API and endpoint client work.
- Use PascalCase for Vue files and TypeScript types, camelCase for TypeScript variables
  and functions, and snake_case for Python names and JSON fields already defined by the API.
  Put pages in `src/views/`, following names like `ClientsView.vue`.
- Use specific names such as `selectedReport` and `executionStatus`. Keep API names intact
  and translate them into readable labels at the UI boundary.

## Dashboard conventions

- Use Title Case for navigation, headings, buttons, filters, status labels, and table
  headers. Examples include **Fix History**, **Approve & Queue**, and **Awaiting Report**.
  Use sentence case for explanations and errors. Preserve names like Boombox, Linux,
  JSON, and UTC, along with the original spelling of query names and data fields.
- Start with the existing Vue components and patterns in `src/components/` and
  `src/views/`. Reuse `StatusBadge`, `SeverityBadge`, the existing charts, native form
  controls, and theme colors from `src/assets/main.css` where they fit. Inline simple
  markup. Add a component only when the existing ones cannot handle the interaction or
  when multiple views need to share it. Do not add a second component library or build
  custom versions of native controls for styling alone.
- Use text as well as color for status. Keep focus visible, use links for navigation and
  buttons for actions, and check narrow layouts. Use the same loading, empty, and error
  patterns as the surrounding view. Explain what actions do, especially when a click
  queues work for later.
- Use the full row to open details and mark the selected row. Reuse `SelectionRow` for
  dashboard lists and a native button or link for actions inside semantic tables.
  Move focus to the opened panel and return it to the row when the panel closes.
  Reuse `SettingSwitch` for on/off settings. Stack detail panels below lists on small
  screens and keep any horizontal scrolling inside the table or code block.
- Treat AI-generated UI changes like any other UI change. Reuse the same components,
  layout patterns, wording, and interaction states. Demo pages use the same UI with
  fictional records, one **Demo Mode** notice, and changes confined to the browser tab.
- Use **Devices** for the inventory and **Activity** for a device's chronological list.
  Use **Client Settings** for the installed agent's configuration, such as assigned
  queries. Use **Platform Settings** for controls that apply across devices, such as
  Discord notifications.
- Sort data tables by useful columns using the shared `SortButton` and `useTableSort`.
  Show the active direction and use `aria-sort` on native table headers. Sort dates
  and numbers by their underlying values. Put search and filters above the table.
  Keep fixed comparisons, such as previous and current observations, in their
  explanatory order.
- Lead detail panels with the selected record and its status. Keep the list scannable
  by moving long summaries and identifiers into the detail panel. Keep the sort and
  filters when closing details and return keyboard focus to the row when possible.
- Use **Dashboard**, **Review**, and **Fix History** for work across devices. Link a
  remediation back to its device activity. Scope history by the underlying device ID.
  Keep full client IDs out of URLs and exports. Ask the operator to choose when a
  hostname matches multiple devices.
- Show historical query reports and observed changes only when the server supplies
  them or Demo Mode is active. Keep query errors, successful empty results, approval
  decisions, and reported script outcomes recognizable at a glance. Label query
  definitions **Assigned Queries** in settings. In a report, label the query picker
  **Queries in This Report** and the returned data **Query Results**. Show report
  analysis status separately from query errors and returned rows.

## AI features

- Use **AI Analysis** for query triage, **Script Generation** for writing remediations,
  and **AI Review** for the recommendation on a proposed script. Show model or provider
  names in details and cost tables where they help explain the result.
- Show when an AI action is pending, complete, unavailable, or failed. Say what happened
  to the underlying work, for example, “Report saved. AI analysis was unavailable.”
  Disable an action while its request is in flight. Show errors in the same place and
  style as other errors for that control, and show the state the server confirmed.
- Keep approval decisions separate from the endpoint's run result.
  Explain when a setting allows the server to queue approved work automatically. Show
  success or failure as an endpoint report and use separate evidence to verify whether
  the issue cleared.

## Verification

There are no automated tests or CI currently. For ordinary verification:

- API import: `cd server/api && uv sync && uv run python -c "import main"`
- Dashboard build: `cd dashboard/frontend/boombox && npm ci && npm run build`

Run only checks relevant to the change, and follow the approval rule above for checks with
side effects or AI cost.
