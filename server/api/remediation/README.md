# Remediation

Fix scripts in the database.

- `save.py`: saves each new fix script as "pending review", asks the LLM judge about it,
  auto-approves it if that's turned on (judge approves and the checks were clean), and
  hands out approved ones.
  It groups findings by attack (process family), so one attack gets one fix even though
  it shows up as several rows on every poll.
- `routes.py`: `GET /api/v1/poll/remediations` hands each approved fix script to its
  client once, sets `execution_status` to `delivered`, and records `delivered_at`.
  After running a script, the client uses `POST /api/v1/remediations/{remediation_id}/result`
  with its `X-Client-Id` and the `id` from the poll. The body contains `status`
  (`succeeded` or `failed`), `exit_code`, `stdout`, and `stderr`. The callback
  returns the stored result, including `execution_status` and `reported_at`.

The dashboard routes (`dashboard/routes.py`) handle the review state (`pending_review`,
`approved`, or `denied`) and return the execution fields in the remediation list and
detail. An approved fix retains that review status through delivery and reporting.
See [the API README](../README.md#remediations) for the client contract and curl examples.
