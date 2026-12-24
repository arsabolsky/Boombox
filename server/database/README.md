# Database

PostgreSQL schema for the Boombox project (Aidan). The API (`server/api`) reads and writes it;
all the SQL is in `server/api/storage/database.py`.

## Setup

`docker compose up` from the repo root creates the database and runs `schema.sql`
automatically the first time. The tables start empty: clients register themselves, and
events and fix scripts are added as the system runs. To empty everything again:
`docker compose down -v`.

To set it up by hand instead, create a PostgreSQL database named `boombox`, then run:

```bash
psql -d boombox -f server/database/schema.sql
```

## Tables

| Table | What's in it | Added by |
|---|---|---|
| `clients` | One row per registered machine: hostname, OS, last seen | the API, when a client registers |
| `events` | Query results that looked bad, as `JSONB` | the API, after Jev flags something |
| `remediations` | Fix scripts and their status: `pending_review`, `approved`, `denied`, `executed`, plus the LLM judge's `judge_decision` and `judge_reason` | the API writes them; the dashboard (or auto-approve) approves or denies |
| `client_queries` | Each client's osquery queries (the defaults for its OS, plus custom ones) | the API on register; the dashboard after that |
| `settings` | Dashboard settings, right now just `auto_approve` | the dashboard (through the API) |

AI costs are not in this database. They're in `~/.boombox/ai-costs.db` (see
`server/api/usage.py`).

You can look at the data with:

```sql
SELECT * FROM clients;
SELECT * FROM events;
SELECT * FROM remediations;
SELECT * FROM client_queries;
SELECT * FROM settings;
```

From the repo root: `docker compose exec database psql -U boombox -d boombox`.

## Relationships

```text
clients.client_id
    ↓
events.client_id, remediations.client_id, client_queries.client_id

events.id
    ↓
remediations.event_id
```

`events.raw_data` uses PostgreSQL `JSONB` so different types of endpoint telemetry can be
stored without requiring the same fields for every event.
