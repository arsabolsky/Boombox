import os
from base64 import b64decode, b64encode
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set")


def get_connection():
    return psycopg.connect(DATABASE_URL)


# Tables and columns added after the first version of schema.sql. Run at startup so an
# existing database gets them too. Same as the end of server/database/schema.sql.
EXTRA_SCHEMA = """
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS judge_decision TEXT;
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS judge_reason TEXT;

ALTER TABLE remediations ADD COLUMN IF NOT EXISTS execution_status TEXT
    CHECK (execution_status IN ('delivered', 'succeeded', 'failed'));
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS delivered_at TIMESTAMPTZ;
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS reported_at TIMESTAMPTZ;
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS execution_exit_code INTEGER;
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS execution_stdout TEXT;
ALTER TABLE remediations ADD COLUMN IF NOT EXISTS execution_stderr TEXT;

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS query_reports (
    id BIGSERIAL PRIMARY KEY,
    client_id UUID NOT NULL REFERENCES clients(client_id) ON DELETE CASCADE,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload BYTEA NOT NULL,
    triage_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (triage_status IN ('pending', 'unavailable', 'failed', 'completed'))
);

CREATE INDEX IF NOT EXISTS idx_query_reports_client_received
    ON query_reports(client_id, received_at DESC, id DESC);

ALTER TABLE query_reports ADD COLUMN IF NOT EXISTS query_versions JSONB;
ALTER TABLE query_reports ADD COLUMN IF NOT EXISTS query_summary JSONB;

CREATE TABLE IF NOT EXISTS query_changes (
    id BIGSERIAL PRIMARY KEY,
    client_id UUID NOT NULL REFERENCES clients(client_id) ON DELETE CASCADE,
    query_name TEXT NOT NULL,
    previous_report_id BIGINT NOT NULL REFERENCES query_reports(id) ON DELETE CASCADE,
    current_report_id BIGINT NOT NULL REFERENCES query_reports(id) ON DELETE CASCADE,
    comparison_keys JSONB NOT NULL,
    UNIQUE (current_report_id, query_name)
);

CREATE INDEX IF NOT EXISTS idx_query_changes_client_report ON query_changes(client_id, current_report_id);
"""


def ensure_schema():
    with get_connection() as conn:
        conn.execute(EXTRA_SCHEMA)


def database_ok():
    """True if the database answers within 2 seconds. Used by GET /health."""
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=2) as conn:
            conn.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False


# ============================================
# CLIENT FUNCTIONS
# ============================================

def insert_client(
    hostname,
    os_name=None,
    os_version=None,
    agent_version=None,
    system_information=None,
):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO clients (
                    hostname,
                    os,
                    os_version,
                    agent_version,
                    system_information
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING client_id;
                """,
                (
                    hostname,
                    os_name,
                    os_version,
                    agent_version,
                    Jsonb(system_information or {}),
                ),
            )

            return cur.fetchone()[0]


def list_endpoints():
    """Every client with the counts the dashboard shows, sorted by hostname.

    os is "linux Ubuntu 24.04.1 LTS" style (os + os_version). The pending_* counts are
    this client's fix scripts still waiting for review, by severity.
    """
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    c.client_id::text AS client_id,
                    c.hostname,
                    CASE
                        WHEN c.os_version IS NOT NULL AND c.os_version <> '' AND c.os IS NOT NULL
                        THEN c.os || ' ' || c.os_version
                        ELSE c.os
                    END AS os,
                    LOWER(c.os) AS os_type,
                    c.os_version,
                    c.last_seen_at AS last_seen,
                    c.status,
                    COUNT(DISTINCT e.id) AS event_count,
                    COUNT(DISTINCT e.id) FILTER (WHERE e.timestamp >= NOW() - INTERVAL '24 hours') AS events_24h,
                    COUNT(DISTINCT r.id) FILTER (WHERE r.status = 'pending_review' AND LOWER(r.severity) = 'critical') AS pending_critical,
                    COUNT(DISTINCT r.id) FILTER (WHERE r.status = 'pending_review' AND LOWER(r.severity) = 'high') AS pending_high,
                    COUNT(DISTINCT r.id) FILTER (WHERE r.status = 'pending_review' AND LOWER(r.severity) = 'medium') AS pending_medium,
                    COUNT(DISTINCT r.id) FILTER (WHERE r.status = 'pending_review' AND LOWER(r.severity) = 'low') AS pending_low,
                    MAX(r.created_at) AS last_alert_at
                FROM clients c
                LEFT JOIN events e ON e.client_id = c.client_id
                LEFT JOIN remediations r ON r.client_id = c.client_id
                GROUP BY c.client_id, c.hostname, c.os, c.os_version, c.last_seen_at, c.status
                ORDER BY c.hostname;
                """
            )

            return cur.fetchall()


def get_client(client_id):
    """One client by id, or None if there's no such client."""
    try:
        client_id = UUID(str(client_id))
    except ValueError:
        return None

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT client_id, hostname, os, status, os_version
                FROM clients
                WHERE client_id = %s;
                """,
                (client_id,),
            )

            return cur.fetchone()


def record_client_activity(client_id, polled=False):
    client_id = UUID(str(client_id))

    with get_connection() as conn:
        with conn.cursor() as cur:
            if polled:
                cur.execute(
                    """
                    UPDATE clients
                    SET last_seen_at = NOW(),
                        last_poll_at = NOW()
                    WHERE client_id = %s;
                    """,
                    (client_id,),
                )
            else:
                cur.execute(
                    """
                    UPDATE clients
                    SET last_seen_at = NOW()
                    WHERE client_id = %s;
                    """,
                    (client_id,),
                )

            return cur.rowcount > 0


# ============================================
# EVENT FUNCTIONS
# ============================================

def open_fingerprints(client_id):
    """Fingerprints of findings that already have an open fix script for this client.

    An open fix is pending review or approved and awaiting delivery.
    The fingerprints are stored in each event's raw_data by remediation/save.py.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT jsonb_array_elements_text(e.raw_data->'fingerprints')
                FROM events e
                JOIN remediations r ON r.event_id = e.id
                WHERE r.client_id = %s
                  AND r.status IN ('pending_review', 'approved')
                  AND r.execution_status IS NULL
                  AND (r.status = 'pending_review' OR r.proposed_script ~ '[^[:space:]]')
                  AND e.raw_data ? 'fingerprints';
                """,
                (UUID(str(client_id)),),
            )

            return {row[0] for row in cur.fetchall()}


def insert_event(client_id, event_type, raw_data):
    client_id = UUID(str(client_id))

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO events (
                    client_id,
                    event_type,
                    raw_data
                )
                VALUES (%s, %s, %s)
                RETURNING id;
                """,
                (
                    client_id,
                    event_type,
                    Jsonb(raw_data),
                ),
            )

            return cur.fetchone()[0]


# ============================================
# REMEDIATION FUNCTIONS
# ============================================

def insert_remediation(
    event_id,
    title,
    summary,
    proposed_script,
    severity,
):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO remediations (
                    client_id,
                    event_id,
                    title,
                    summary,
                    proposed_script,
                    severity
                )
                SELECT
                    client_id,
                    id,
                    %s,
                    %s,
                    %s,
                    %s
                FROM events
                WHERE id = %s
                RETURNING id;
                """,
                (
                    title,
                    summary,
                    proposed_script,
                    severity,
                    event_id,
                ),
            )

            row = cur.fetchone()

            return row[0] if row else None


# The columns the dashboard gets for each fix script, with the client's hostname.
REMEDIATION_COLUMNS = """
    r.id,
    r.event_id,
    r.title,
    r.summary,
    r.proposed_script,
    r.severity,
    r.status,
    r.created_at,
    r.reviewed_at,
    r.reviewed_by,
    r.client_id::text AS client_id,
    c.hostname,
    r.judge_decision,
    r.judge_reason,
    r.execution_status,
    r.delivered_at,
    r.reported_at,
    r.execution_exit_code AS exit_code,
    r.execution_stdout AS stdout,
    r.execution_stderr AS stderr
"""


def list_remediations():
    """Every fix script, newest first."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                SELECT {REMEDIATION_COLUMNS}
                FROM remediations r
                LEFT JOIN clients c ON c.client_id = r.client_id
                ORDER BY r.created_at DESC;
                """
            )

            rows = cur.fetchall()

    for row in rows:
        row["stdout"] = _decode_remediation_output(row["stdout"])
        row["stderr"] = _decode_remediation_output(row["stderr"])
    return rows


def get_remediation(remediation_id):
    """One fix script, or None if there's no such id."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                SELECT {REMEDIATION_COLUMNS}
                FROM remediations r
                LEFT JOIN clients c ON c.client_id = r.client_id
                WHERE r.id = %s;
                """,
                (remediation_id,),
            )

            row = cur.fetchone()

    if row is not None:
        row["stdout"] = _decode_remediation_output(row["stdout"])
        row["stderr"] = _decode_remediation_output(row["stderr"])
    return row


def update_remediation_script(remediation_id, script):
    """Replace the script of a fix still waiting for review. True if it changed."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE remediations
                SET proposed_script = %s
                WHERE id = %s
                  AND status = 'pending_review';
                """,
                (script, remediation_id),
            )

            return cur.rowcount > 0


def review_remediation(remediation_id, status, reviewed_by):
    """Approve or deny a fix still waiting for review.

    Returns the updated id, status, reviewed_at and reviewed_by, or None if the fix
    can't be reviewed. Approval requires a script with at least one non-whitespace character.
    """
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE remediations
                SET
                    status = %s,
                    reviewed_at = NOW(),
                    reviewed_by = %s
                WHERE id = %s
                  AND status = 'pending_review'
                  AND (%s <> 'approved' OR proposed_script ~ '[^[:space:]]')
                RETURNING id, status, reviewed_at, reviewed_by;
                """,
                (status, reviewed_by, remediation_id, status),
            )

            return cur.fetchone()


def take_approved_remediations(client_id):
    """Return this client's approved scripts and mark them delivered in one update.

    Only scripts awaiting delivery qualify, so each script is returned once.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE remediations
                SET execution_status = 'delivered',
                    delivered_at = NOW()
                WHERE client_id = %s
                  AND status = 'approved'
                  AND execution_status IS NULL
                  AND proposed_script ~ '[^[:space:]]'
                RETURNING id, proposed_script;
                """,
                (UUID(str(client_id)),),
            )

            return cur.fetchall()


REMEDIATION_RESULT_COLUMNS = """
    id,
    execution_status,
    execution_exit_code AS exit_code,
    execution_stdout AS stdout,
    execution_stderr AS stderr,
    reported_at
"""


def _decode_remediation_output(output: str | None) -> str | None:
    """Decode Base64 execution output, preserving NULL for scripts that have not reported."""
    if output is None:
        return None
    return b64decode(output).decode("utf-8")


def record_remediation_result(
    remediation_id: int,
    client_id: str,
    status: str,
    exit_code: int,
    stdout: str,
    stderr: str,
) -> tuple[str, dict | None]:
    """Save the first final result for a delivered script, or accept an identical retry."""
    owner = UUID(client_id)
    # PostgreSQL TEXT cannot store NUL characters from process output directly.
    result = (
        status,
        exit_code,
        b64encode(stdout.encode("utf-8")).decode("ascii"),
        b64encode(stderr.encode("utf-8")).decode("ascii"),
    )
    outcome = "saved"
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                UPDATE remediations
                SET execution_status = %s,
                    execution_exit_code = %s,
                    execution_stdout = %s,
                    execution_stderr = %s,
                    reported_at = NOW()
                WHERE id = %s AND client_id = %s AND execution_status = 'delivered'
                RETURNING {REMEDIATION_RESULT_COLUMNS};
                """,
                (*result, remediation_id, owner),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    f"""
                    SELECT {REMEDIATION_RESULT_COLUMNS}
                    FROM remediations
                    WHERE id = %s AND client_id = %s;
                    """,
                    (remediation_id, owner),
                )
                row = cur.fetchone()
                if row is None:
                    return "not_found", None
                stored_result = (row["execution_status"], row["exit_code"], row["stdout"], row["stderr"])
                if stored_result != result:
                    outcome = "conflict"

    row["stdout"] = _decode_remediation_output(row["stdout"])
    row["stderr"] = _decode_remediation_output(row["stderr"])
    return outcome, row


# ============================================
# CLIENT QUERY FUNCTIONS
# ============================================

def create_client_query(
    client_id,
    query_name,
    query_configuration,
    enabled=True,
):
    client_id = UUID(str(client_id))

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO client_queries (
                    client_id,
                    query_name,
                    query_configuration,
                    enabled
                )
                VALUES (%s, %s, %s, %s)
                RETURNING query_id;
                """,
                (
                    client_id,
                    query_name,
                    Jsonb(query_configuration),
                    enabled,
                ),
            )

            return cur.fetchone()[0]


CLIENT_QUERY_COLUMNS = """
    query_id,
    client_id::text AS client_id,
    query_name,
    query_configuration,
    enabled,
    version,
    created_at,
    updated_at
"""


def get_client_queries(client_id, enabled_only=True):
    """One client's extra queries, sorted by name. Used by ingest/queries.py and the dashboard."""
    client_id = UUID(str(client_id))

    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                SELECT {CLIENT_QUERY_COLUMNS}
                FROM client_queries
                WHERE client_id = %s
                  AND (enabled OR NOT %s)
                ORDER BY query_name;
                """,
                (client_id, enabled_only),
            )

            return cur.fetchall()


def update_client_query(query_id, query_configuration, enabled, query_name=None):
    """Change a query (and its name, if given) and add 1 to its version.
    The updated row, or None if there's no such id."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                UPDATE client_queries
                SET
                    query_name = COALESCE(%s, query_name),
                    query_configuration = %s,
                    enabled = %s,
                    version = version + 1,
                    updated_at = NOW()
                WHERE query_id = %s
                RETURNING {CLIENT_QUERY_COLUMNS};
                """,
                (query_name, Jsonb(query_configuration), enabled, query_id),
            )

            return cur.fetchone()


def delete_client_query(query_id):
    """Remove one of a client's queries. True if it existed."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM client_queries WHERE query_id = %s;", (query_id,))
            return cur.rowcount > 0


def add_client_queries(client_id, queries):
    """Add (name, query_configuration) pairs to a client, skipping names it already has,
    and mark the client as having had its default queries added (see ingest/queries.py).
    Returns how many were added."""
    client_id = UUID(str(client_id))

    with get_connection() as conn:
        with conn.cursor() as cur:
            added = 0
            for name, configuration in queries:
                cur.execute(
                    """
                    INSERT INTO client_queries (client_id, query_name, query_configuration)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (client_id, query_name) DO NOTHING;
                    """,
                    (client_id, name, Jsonb(configuration)),
                )
                added += cur.rowcount
            cur.execute(
                """
                UPDATE clients
                SET system_information = system_information || '{"default_queries_added": true}'::jsonb
                WHERE client_id = %s;
                """,
                (client_id,),
            )
            return added


def clients_without_default_queries():
    """(client_id, os) of clients that never had their default queries added."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT client_id, os
                FROM clients
                WHERE NOT system_information ? 'default_queries_added';
                """
            )
            return cur.fetchall()


def set_client_status(client_id, status):
    """Set a client to 'active' or 'disabled'. True if the client exists.
    A disabled client gets a 403 on every request (auth.py), so it runs nothing new."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE clients SET status = %s WHERE client_id = %s;", (status, UUID(str(client_id))))
            return cur.rowcount > 0



# ============================================
# LLM JUDGE, SETTINGS  (AI costs are in their own file: usage.py)
# ============================================

def set_judge_result(remediation_id, decision, reason):
    with get_connection() as conn:
        conn.execute(
            "UPDATE remediations SET judge_decision = %s, judge_reason = %s WHERE id = %s;",
            (decision, reason, remediation_id),
        )


def update_setting_fields(key, values):
    """Update supplied fields of one JSON setting without losing concurrent edits."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (%s, %s)
            ON CONFLICT (key) DO UPDATE SET value = settings.value || EXCLUDED.value;
            """,
            (key, Jsonb(values)),
        )


def get_setting(key, default=None):
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = %s;", (key,)).fetchone()
        return row[0] if row else default


def set_setting(key, value):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (%s, %s)
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;
            """,
            (key, Jsonb(value)),
        )


# ============================================
# QUERY REPORT HISTORY
# ============================================

def set_query_report_triage_status(report_id: int, status: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE query_reports SET triage_status = %s WHERE id = %s;",
            (status, report_id),
        )
