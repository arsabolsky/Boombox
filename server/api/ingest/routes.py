"""Client endpoints: register, get queries to run, send back results.

  1. Client:  POST /api/v1/clients       -> register once, get a client_id
  2. Client:  GET  /api/v1/poll/queries  -> the osquery queries to run
  3. Client:  POST /api/v1/results       -> the rows from those queries
              The server runs the pipeline:
                triage/decision.py         is anything bad?                 (answers right away)
                analysis/remediation.py    if so, write a script to fix it  (in the background)
                remediation/save.py        save it for a person to review   (in the background)

Who the client is comes from auth.py (the X-Client-Id header).
These endpoints only ever return that client's own data.
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from ai import keys_missing
from auth import current_client
from ingest.queries import add_default_queries, queries_for
from remediation.save import write_and_save_fix
from schemas import Client, Decision, Query, RegisterRequest, RegisterResponse, Results
from storage.database import (
    insert_client,
    record_client_activity,
    save_query_report,
    set_query_report_triage_status,
)
from triage.decision import decide

router = APIRouter(prefix="/api/v1", tags=["client"])


@router.post("/clients", response_model=RegisterResponse)
def register(body: RegisterRequest):
    """Register a new client. Do this once and save the client_id it returns.

    The client starts with the default queries for its OS (see ingest/queries.py).
    """
    client_id = insert_client(
        hostname=body.hostname,
        os_name=body.os,
        os_version=body.os_version,
    )
    add_default_queries(client_id, body.os)
    return RegisterResponse(client_id=str(client_id))


@router.get("/poll/queries", response_model=list[Query])
def poll_queries(client: Client = Depends(current_client)):
    """Called by the client every few minutes: the osquery queries to run now.

    Run each one, then POST the rows to /api/v1/results.
    """
    record_client_activity(client.client_id, polled=True)
    return queries_for(client)


async def query_report_body(request: Request) -> bytes:
    """Get the original body FastAPI buffered for validation."""
    return await request.body()


@router.post("/results", response_model=Decision)
def results(
    body: Results,
    background: BackgroundTasks,
    client: Client = Depends(current_client),
    payload: bytes = Depends(query_report_body),
):
    """Called by the client with the rows from the queries it ran.

    Saves the full report before triage and returns the triage decision.
    If a finding needs a fix script, the server prepares it in the background.
    """
    report_id = save_query_report(client.client_id, payload)
    missing = keys_missing()
    if missing:
        set_query_report_triage_status(report_id, "unavailable")
        raise HTTPException(
            status_code=503,
            detail="Query report saved. Triage is unavailable because the server is missing "
            f"AI configuration ({' and '.join(missing)}).",
        )

    ok_results = [r for r in body.results if r.error is None]
    try:
        decision = decide(client, ok_results)
    except Exception:
        set_query_report_triage_status(report_id, "failed")
        raise

    set_query_report_triage_status(report_id, "completed")
    if decision.verdict != "benign":
        background.add_task(write_and_save_fix, client, decision, ok_results)
    return decision
