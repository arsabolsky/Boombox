# Ingest

Where clients register, get their queries, and send back results.

- `routes.py`: `POST /api/v1/clients` registers a client; `GET /api/v1/poll/queries` hands
  out the queries to run; `POST /api/v1/results` takes the rows back and runs the pipeline
  (triage → analysis → remediation).
- `queries.py`: the catalog of ready-made osquery queries for Linux and Windows. A new
  client gets the standard ones; after that, each client's queries live in the database
  (`client_queries`) and are managed on the dashboard's Clients page.
