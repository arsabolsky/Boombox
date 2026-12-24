# Server

Two parts, each in its own folder and its own Docker container:

| Folder | What it is | Port |
|---|---|---|
| [`api/`](api/README.md) | Python (FastAPI). The one API: clients register, poll for queries and fix scripts, and send results; the dashboard reviews fix scripts. Runs the AI. | 8080 |
| [`database/`](database/README.md) | PostgreSQL tables. Only the API reads and writes it. | 5432 |

## Run everything

From the repo root:

```bash
cp .env.example .env          # add the AI keys if you have them
docker compose up --build
```

- API: http://localhost:8080/docs (try every endpoint in the browser)
- Dashboard website: http://localhost (it reaches the API through nginx at `/api`)

The database starts empty. To empty it again: `docker compose down -v`, then
`docker compose up`.

Without the AI keys everything works except `POST /api/v1/results`, which answers 503.
