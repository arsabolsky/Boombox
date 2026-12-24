# How Boombox works

The full story of the project (steps, design decisions, problems and fixes, setup, and
references) is in [WRITEUP.md](WRITEUP.md).

```mermaid
flowchart LR
    C["Clients<br/>Linux + Windows<br/>osquery"] -- "results" --> CA["Boombox API :8080<br/>Python"]
    CA -- "classify rows" --> J["TypeSafe Jev"]
    CA -- "write a fix, then judge it" --> O["OpenAI GPT-6.1 Sol"]
    CA <--> DB[("PostgreSQL")]
    WEB["Dashboard :80<br/>Vue + nginx"] -- "/api" --> CA
    P(["Reviewer"]) -- "approve / edit / deny" --> WEB
    CA -- "approved scripts" --> C
```

More diagrams (one attack start to finish, the AI pipeline, a fix's life, the
infrastructure) are in [WRITEUP.md](WRITEUP.md#1-what-we-built).

1. A new client registers once (`POST /api/v1/clients`) and gets a `client_id`.
2. Every 10 seconds (by default), the client polls for queries to run (`GET /api/v1/poll/queries`).
3. The client runs the queries with osquery and sends back the rows (`POST /api/v1/results`).
4. Jev labels each row benign, suspicious or malicious.
5. If anything is flagged, OpenAI writes one bash or PowerShell script to fix the whole
   attack, and it's saved in the database as "pending review".
6. The LLM judge (a second OpenAI call) grades the script: approve or needs review, a risk
   level and a reason.
7. A person approves, edits, or denies it on the dashboard. With auto-approve turned on, a
   fix the judge approves (and that passed the automatic checks) is approved right away.
8. The client polls for approved fix scripts (`GET /api/v1/poll/remediations`) and runs
   them. Each one is marked executed as it's handed out, so it's only sent once.

Each client has its own list of queries (it starts with the standard ones for its OS), managed on the dashboard's Clients page.

Every AI call is logged with its tokens and cost in `~/.boombox/ai-costs.db` (SQLite). Fixes
cost about 2¢ per attack. Triage (Jev) costs about $0.0000123 per row on every poll, so a
200-process server polled every 10 seconds costs about $0.89 an hour. See
[WRITEUP.md](WRITEUP.md#5-problems-we-hit-and-how-we-solved-them).

| Part | Language | Port | Folder | Owner |
|---|---|---|---|---|
| API + AI (clients and dashboard) | Python (FastAPI) | 8080 | `server/api` | Andrew |
| Dashboard website | Vue | 80 | `dashboard/` | Xander |
| Database | PostgreSQL | 5432 | `server/database` | Aidan |
| Linux client | Go | | `client/linux` | Kade |
| Windows client | Go | | `client/windows-client` | Mateo |
| Infrastructure | Proxmox, Docker, Tailscale | | | Ethan Simon |
| Live demo | Docker | | `demo/` | Andrew |

One API serves both the clients and the dashboard. During CYBER 344 the dashboard had its
own Go API (Xander); on the `301R` branch its endpoints moved into the Python API.

## Infrastructure

Everything runs on virtual machines on a Proxmox server (`us-heritage-1`), reached over
Tailscale. The clients only make outgoing requests, so they need no open ports:

- **Server** (`CYBER-344-Server`, Linux): runs the whole backend with `docker compose up`.
- **Linux client** (`cyber-344`): runs Kade's client as a systemd service.
- **Windows client** (`DESKTOP-S3G51BE`): runs Mateo's client as a Windows service (NSSM).

## Who did what

**Aidan McEwan: database and API support**
- Designed the PostgreSQL schema (`server/database/schema.sql`): clients, events,
  remediations (with their review status), and per-client queries.
- Planned client authentication with Ethan: each client gets one unique id that acts as
  its token. Aidan built it into the schema as the `clients` table's UUID `client_id`,
  which every other table is tied to.
- Wrote the first remediations API in Python (list, create, approve, deny) and the
  database functions behind it (`storage/database.py`). Both were later folded into the
  client API.
- Added client support to both APIs: client registration and events in the Python API,
  and per-client queries plus approve/deny in Xander's Go dashboard API
  (`/api/v1/clients/{client_id}/queries`, `/api/v1/client-queries`), with the matching
  calls in the dashboard website.

**Kade Onines: Linux client**
- Built the Linux client in Go (`client/linux`): runs the server's osquery queries, sends
  the results, registers when it starts, and runs approved fix scripts.
- Set it up as a systemd service with restart on failure, and added detailed logging.
- Wrote the first project task list.

**Andrew Sabolsky: client API, AI pipeline**
- Set up the repository structure, the documentation, and the task split.
- Built the client API (`server/client-api`, now `server/api`): registration, polling for
  queries and fix scripts, and receiving results.
- Built the AI pipeline: TypeSafe Jev to classify every row, OpenAI to write fix scripts,
  grouping findings into one fix per attack, filtering out Boombox's own traffic,
  and automatic checks on every script.
- Merged everyone's parts into one layout, put the whole backend in Docker Compose, and
  made the dashboard website survive restarts (nginx).
- Built the live demo (`demo/`).
- On the `301R` branch (CS 301R): merged both APIs into one Python API, and added the LLM
  judge, auto-approve, per-client query management on the dashboard, AI cost tracking, a
  Bruno collection, and `demo/herdr-demo.sh`.

**Ethan Simon: infrastructure**
- Set up the Proxmox virtual machines for the server and both clients, and network access
  for the team.
- Made every Docker service restart automatically (`restart: unless-stopped`).
- Fixed the server VM's CPU setting so the dashboard could build there (see the write-up).

**Mateo Vallejo: Windows client**
- Built the Windows client in Go (`Windows-client-go`): registration, query and
  remediation polling with retries and backoff, and running approved fixes as PowerShell.
- Packaged it as a Windows service with NSSM, with install and uninstall scripts that lock
  down its folder to administrators.

**Xander Whitby: dashboard**
- Built the dashboard API in Go (`server/dashboard-api`) on the shared database. (On the
  `301R` branch its endpoints moved into the Python API; it's still on `main`.)
- Built the Vue dashboard website: review queue, backlog, analytics dashboard, and clients
  page; approve, deny, and edit fix scripts before they run; client columns everywhere.
