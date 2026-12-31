#!/usr/bin/env bash
set -euo pipefail

: "${BASE_URL:?Set BASE_URL to the API base URL}"
: "${CLIENT_ID:?Set CLIENT_ID to the registered test client ID}"
: "${REMEDIATION_ID:?Set REMEDIATION_ID to the approved remediation ID}"

if [[ ! "$REMEDIATION_ID" =~ ^[1-9][0-9]*$ ]]; then
  printf 'REMEDIATION_ID must be a positive integer.\n' >&2
  exit 1
fi

if ! command -v jq >/dev/null; then
  printf 'jq is required to read the poll response and show the execution result.\n' >&2
  exit 1
fi

api_url="${BASE_URL%/}/api/v1"
client_header="X-Client-Id: ${CLIENT_ID}"
remediation_url="${api_url}/remediations/${REMEDIATION_ID}"

poll_response="$(curl --disable --fail --silent --show-error \
  --header "$client_header" "${api_url}/poll/remediations")"

if ! jq --exit-status --arg id "$REMEDIATION_ID" \
  'any(.[]; (.id | tostring) == $id)' <<< "$poll_response" >/dev/null; then
  printf 'Remediation %s was absent from the poll response.\n' "$REMEDIATION_ID" >&2
  exit 1
fi

curl --disable --fail --silent --show-error --output /dev/null \
  --header "$client_header" --header 'Content-Type: application/json' \
  --data '{"status":"succeeded","exit_code":0,"stdout":"Sample remediation output\n","stderr":""}' \
  "${remediation_url}/result"

curl --disable --fail --silent --show-error "${remediation_url}" \
  | jq '{id, execution_status, exit_code, stdout, stderr, reported_at}'
