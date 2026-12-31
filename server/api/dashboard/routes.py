"""Dashboard endpoints: see the clients, review fix scripts, give clients extra queries.

  GET    /api/v1/endpoints                      every client, with event and pending-fix counts
  GET    /api/v1/settings                       {"auto_approve": ...}
  PUT    /api/v1/settings                       turn auto-approve (by the LLM judge) on or off
  GET    /api/v1/usage?days=7                   AI calls and estimated cost, by purpose and model
  POST   /api/v1/clients/{client_id}/disable    stop serving a client (it can be enabled again)
  POST   /api/v1/clients/{client_id}/enable     serve it again
  GET  /api/v1/remediations                     every fix script, newest first
  POST /api/v1/remediations                     write a fix script by hand for one client
  GET  /api/v1/remediations/{id}                one fix script
  PUT  /api/v1/remediations/{id}/script         edit a script that is still pending review
  POST /api/v1/remediations/{id}/approve        approve it: the client runs it on its next poll
  POST /api/v1/remediations/{id}/deny           deny it: it never reaches the client
  GET    /api/v1/default-queries?os=linux       the ready-made queries for an OS (ingest/queries.py)
  GET    /api/v1/clients/{client_id}/queries    every query a client has, on or off
  POST   /api/v1/client-queries                 give a client a query (from the defaults, or custom)
  PUT    /api/v1/client-queries/{id}            change a query, or turn it on or off
  DELETE /api/v1/client-queries/{id}            take a query away from its client

The dashboard website (dashboard/) calls these through nginx. They don't check who
is calling yet: anyone who can reach the server can review fixes and change queries.
"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Response
from psycopg.errors import UniqueViolation

from ingest.queries import catalog_for
from platform_config import configuration
from storage.query_history import get_report, list_history

from schemas import (
    ClientQuery,
    ClientQueryEdit,
    CreatedClientQuery,
    ClientStatus,
    CreatedRemediation,
    DefaultQuery,
    Endpoint,
    NewClientQuery,
    NewRemediation,
    RemediationRecord,
    Review,
    ReviewResult,
    ScriptEdit,
    Settings,
    SettingsUpdate,
    UsageSummary,
)
from storage.database import (
    create_client_query,
    delete_client_query,
    get_client,
    get_client_queries,
    get_setting,
    get_remediation,
    insert_event,
    insert_remediation,
    list_endpoints,
    list_remediations,
    review_remediation,
    set_client_status,
    set_setting,
    update_client_query,
    update_remediation_script,
)
from usage import averages as usage_averages
from usage import summary as usage_summary

router = APIRouter(prefix="/api/v1", tags=["dashboard"])

RemediationId = Path(gt=0, description="The fix script's id")


def find_remediation(remediation_id: int) -> dict:
    row = get_remediation(remediation_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Remediation {remediation_id} does not exist")
    return row


# ----- Clients --------------------------------------------------------------------


@router.get("/endpoints", response_model=list[Endpoint])
def endpoints():
    """Every registered client, sorted by hostname, with the counts the dashboard shows."""
    return list_endpoints()


def set_status(client_id: UUID, status: Literal["active", "disabled"]) -> ClientStatus:
    if not set_client_status(client_id, status):
        raise HTTPException(status_code=404, detail=f"Client {client_id} does not exist")
    return ClientStatus(client_id=str(client_id), status=status)


@router.post("/clients/{client_id}/disable", response_model=ClientStatus)
def disable_client(client_id: UUID):
    """Stop serving a client: it gets a 403 on every request, so it runs no new queries or fixes.
    Its history stays, and it can be enabled again."""
    return set_status(client_id, "disabled")


@router.post("/clients/{client_id}/enable", response_model=ClientStatus)
def enable_client(client_id: UUID):
    """Serve a disabled client again."""
    return set_status(client_id, "active")



# ----- Settings and AI cost -------------------------------------------------------


@router.get("/settings", response_model=Settings)
def settings():
    """Dashboard settings."""
    return Settings(
        auto_approve=get_setting("auto_approve", False),
        discord_notifications_enabled=get_setting("discord_notifications_enabled", True),
        discord_webhook_configured=configuration().configured("DISCORD_WEBHOOK_URL"),
    )


@router.put("/settings", response_model=Settings)
def change_settings(body: SettingsUpdate):
    """Persist supplied preferences, leaving other settings unchanged."""
    for key, value in body.model_dump(exclude_none=True).items():
        set_setting(key, value)
    return settings()


@router.get("/usage", response_model=UsageSummary)
def usage(days: int = Query(7, ge=1, le=365)):
    """AI calls in the last `days` days with their estimated cost, by purpose and model."""
    rows = usage_summary(days)
    total = round(sum(r["cost_usd"] for r in rows), 6)
    return UsageSummary(days=days, total_cost_usd=total, rows=rows, **usage_averages(days))


# ----- Fix scripts ----------------------------------------------------------------


@router.get("/remediations", response_model=list[RemediationRecord])
def remediations():
    """Every fix script, newest first."""
    return list_remediations()


@router.post("/remediations", response_model=CreatedRemediation)
def create_remediation(body: NewRemediation):
    """Write a fix script by hand for one client. It starts as pending_review, like the AI's.

    Every fix belongs to an event, so this saves a "manual" event for the client first.
    """
    if get_client(body.client_id) is None:
        raise HTTPException(status_code=404, detail=f"Client {body.client_id} does not exist")
    event_id = insert_event(body.client_id, "manual", {"source": "dashboard", "created_by": body.created_by})
    remediation_id = insert_remediation(event_id, body.title, body.summary, body.proposed_script, body.severity)
    return CreatedRemediation(id=remediation_id, status="pending_review")


@router.get("/remediations/{remediation_id}", response_model=RemediationRecord)
def remediation(remediation_id: int = RemediationId):
    """One fix script."""
    return find_remediation(remediation_id)


@router.put("/remediations/{remediation_id}/script", response_model=RemediationRecord)
def edit_script(body: ScriptEdit, remediation_id: int = RemediationId):
    """Replace the script before approving it. Only works while it is pending review."""
    if not update_remediation_script(remediation_id, body.proposed_script):
        find_remediation(remediation_id)  # 404 if it doesn't exist
        raise HTTPException(
            status_code=409,
            detail=f"Remediation {remediation_id} has already been reviewed and cannot be edited",
        )
    return find_remediation(remediation_id)


def review(remediation_id: int, status: Literal["approved", "denied"], body: Review) -> dict:
    row = review_remediation(remediation_id, status, body.reviewed_by)
    if row is None:
        current = find_remediation(remediation_id)  # 404 if it doesn't exist
        if current["status"] == "pending_review" and status == "approved":
            raise HTTPException(status_code=409, detail="Add a script before approving this remediation.")
        raise HTTPException(
            status_code=409,
            detail=f"Remediation {remediation_id} has already been reviewed (it is {current['status']})",
        )
    return row


@router.post("/remediations/{remediation_id}/approve", response_model=ReviewResult)
def approve(body: Review, remediation_id: int = RemediationId):
    """Approve a nonempty script for pickup on the endpoint’s next poll."""
    return review(remediation_id, "approved", body)


@router.post("/remediations/{remediation_id}/deny", response_model=ReviewResult)
def deny(body: Review, remediation_id: int = RemediationId):
    """Deny a fix script. It never reaches the client."""
    return review(remediation_id, "denied", body)


# ----- Each client's queries ------------------------------------------------------
# A client runs its queries that are turned on, every time it polls (ingest/queries.py).


@router.get("/default-queries", response_model=list[DefaultQuery])
def default_queries(os: Literal["linux", "windows"]):
    """The ready-made queries for an OS. add_on_register ones are given to every new client."""
    return catalog_for(os)


@router.get("/clients/{client_id}/queries", response_model=list[ClientQuery])
def client_queries(client_id: UUID, enabled_only: bool = False):
    """Every query a client has, sorted by name. enabled_only=true leaves out turned-off ones."""
    return get_client_queries(client_id, enabled_only)


@router.post("/client-queries", response_model=CreatedClientQuery)
def add_client_query(body: NewClientQuery):
    """Give one client a query. Put the SQL in query_configuration.query. Names are unique per client."""
    if get_client(body.client_id) is None:
        raise HTTPException(status_code=404, detail=f"Client {body.client_id} does not exist")
    try:
        query_id = create_client_query(body.client_id, body.query_name, body.query_configuration, body.enabled)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"This client already has a query named {body.query_name!r}")
    return CreatedClientQuery(query_id=query_id, client_id=str(body.client_id))


@router.put("/client-queries/{query_id}", response_model=ClientQuery)
def edit_client_query(body: ClientQueryEdit, query_id: int = Path(gt=0)):
    """Change a query, rename it, or turn it on or off. Its version goes up by 1."""
    try:
        row = update_client_query(query_id, body.query_configuration, body.enabled, body.query_name)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"This client already has a query named {body.query_name!r}")
    if row is None:
        raise HTTPException(status_code=404, detail=f"Client query {query_id} does not exist")
    return row


@router.delete("/client-queries/{query_id}", status_code=204)
def remove_client_query(query_id: int = Path(gt=0)):
    """Take a query away from its client. It can be added again from the defaults or as a custom query."""
    if not delete_client_query(query_id):
        raise HTTPException(status_code=404, detail=f"Client query {query_id} does not exist")
    return Response(status_code=204)


@router.get("/clients/{client_id}/query-history")
def query_history(client_id: UUID, response: Response, limit: int = Query(50, ge=1, le=100),
                  before: int | None = Query(None, ge=1)):
    """List report summaries and detected query changes for one device."""
    response.headers["Cache-Control"] = "no-store"
    return list_history(client_id, limit, before)


@router.get("/clients/{client_id}/query-reports/{report_id}")
def query_report(client_id: UUID, report_id: int, response: Response):
    """Open one stored report from this device, including its full result rows."""
    report = get_report(client_id, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Query report not found for this device.")
    response.headers["Cache-Control"] = "no-store"
    return report
