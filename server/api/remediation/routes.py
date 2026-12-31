"""Client endpoints for delivering approved fix scripts and recording execution results.

  Client:  GET /api/v1/poll/remediations  -> approved fix scripts to run (each one is sent once)
           POST /api/v1/remediations/{remediation_id}/result  -> report a script's final result
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path

from auth import current_client
from remediation.save import approved_scripts
from schemas import Client, Remediation, RemediationResult, RemediationResultResponse
from storage.database import record_client_activity, record_remediation_result

router = APIRouter(prefix="/api/v1", tags=["client"])


@router.get("/poll/remediations", response_model=list[Remediation])
def poll_remediations(client: Client = Depends(current_client)):
    """Return approved fix scripts for the client to run.

    The server marks each script delivered as it hands it out, so each script
    is sent only once.
    """
    record_client_activity(client.client_id, polled=True)
    return approved_scripts(client)


@router.post(
    "/remediations/{remediation_id}/result",
    response_model=RemediationResultResponse,
    responses={
        404: {"description": "Remediation not found for this client"},
        409: {"description": "Remediation has not been delivered or has a different stored result"},
    },
)
def report_remediation_result(
    remediation_id: Annotated[int, Path(gt=0)],
    result: RemediationResult,
    client: Client = Depends(current_client),
):
    """Store a delivered script's final result and return it on identical retries."""
    outcome, row = record_remediation_result(
        remediation_id, client.client_id, result.status, result.exit_code, result.stdout, result.stderr,
    )
    if outcome == "not_found":
        raise HTTPException(status_code=404, detail="Remediation not found for this client.")
    if outcome == "conflict":
        raise HTTPException(status_code=409, detail="Remediation has not been delivered or has a different stored result.")
    return row
