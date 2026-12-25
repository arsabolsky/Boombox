# Boombox

An AI-assisted EDR (endpoint detection and response) proof of concept.

Clients on Windows and Linux machines run osquery queries and send the results to the
server. A decision model (TypeSafe Jev) flags anything suspicious, a remediation model
(OpenAI) writes a script to fix it, and an LLM judge grades the script. A person approves
it on the dashboard before the client runs it, or, with auto-approve turned on, the judge's
approval is enough.

- [docs/WRITEUP.md](docs/WRITEUP.md): the project write-up: steps we took, design
  decisions, problems and how we solved them, setup, and references.
- [docs/README.md](docs/README.md): how the pieces fit together, and who did what.

## Repository layout

```
.
├── client/              # Runs on monitored machines
│   ├── linux            # Go
│   └── windows          # Go
├── server/
│   ├── api/             # Python: the one API for clients and the dashboard, plus the AI
│   └── database/        # PostgreSQL tables
├── dashboard/           # Vue website where people approve fixes
├── demo/                # Live demo: a reverse shell that Boombox catches and closes
└── docs/                # The write-up, how it all fits together, and diagrams
```

## Getting started

1. Copy `.env.example` to `.env`. Add the AI keys if you have them (never commit `.env`).
2. From the repo root: `docker compose up --build`
3. Open:
   - http://localhost: the dashboard website
   - http://localhost:8080/docs: the API, where you can try every endpoint in the browser

The database starts empty. To empty it again: `docker compose down -v`.

More detail is in [server/README.md](server/README.md).
