"""Archive reports and detect row differences for queries configured to track changes."""

import json
from collections import Counter
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from storage.database import get_connection


def summarize(results):
    return [
        {"name": entry["name"].replace("\x00", ""), "row_count": len(entry.get("rows", [])),
         "failed": entry.get("error") is not None}
        for entry in results
    ]


def record_query_poll(client_id, queries):
    """Remember exactly which query revisions this client was given."""
    versions = {}
    for query in queries:
        config = query["query_configuration"]
        keys = config.get("comparison_keys")
        versions[query["query_name"]] = {
            "id": query["query_id"],
            "version": query["version"],
            "track_changes": config.get("track_changes", config.get("source") == "custom") is True,
            "keys": keys if isinstance(keys, list) and all(isinstance(key, str) for key in keys) else [],
        }
    with get_connection() as conn:
        conn.execute(
            """UPDATE clients SET last_seen_at = NOW(), last_poll_at = NOW(),
                   system_information = system_information || %s WHERE client_id = %s""",
            (Jsonb({"polled_queries": versions}), UUID(client_id)),
        )


def row_counts(rows):
    return Counter(json.dumps(row, sort_keys=True, separators=(",", ":")) for row in rows)


def save_report(client_id, payload, results):
    owner = UUID(client_id)
    # Serializing per device keeps an overlapping submission from creating two changes
    # against the same previous report.
    with get_connection() as conn:
        versions = conn.execute(
            "SELECT system_information->'polled_queries' FROM clients WHERE client_id = %s FOR UPDATE",
            (owner,),
        ).fetchone()[0] or {}
        report_id, received_at = conn.execute(
            """INSERT INTO query_reports (client_id, payload, query_versions, query_summary)
               VALUES (%s, %s, %s, %s) RETURNING id, received_at""",
            (owner, payload, Jsonb(versions), Jsonb(summarize(results))),
        ).fetchone()
        conn.execute(
            "UPDATE clients SET last_seen_at = GREATEST(last_seen_at, %s) WHERE client_id = %s",
            (received_at, owner),
        )
        names = Counter(entry["name"] for entry in results)
        for entry in results:
            name = entry["name"]
            version = versions.get(name)
            if not version or not version["track_changes"] or entry.get("error") is not None or names[name] != 1:
                continue
            previous = conn.execute(
                """SELECT id, payload FROM query_reports
                   WHERE client_id = %s AND id < %s
                     AND query_versions -> %s = %s
                     AND query_summary @> %s
                   ORDER BY id DESC LIMIT 1""",
                (owner, report_id, name, Jsonb(version), Jsonb([{"name": name, "failed": False}])),
            ).fetchone()
            if previous is None:
                continue
            candidates = [result for result in json.loads(previous[1])["results"] if result["name"] == name]
            if len(candidates) != 1 or candidates[0].get("error") is not None:
                continue
            if row_counts(candidates[0].get("rows", [])) == row_counts(entry.get("rows", [])):
                continue
            conn.execute(
                """INSERT INTO query_changes
                   (client_id, query_name, previous_report_id, current_report_id, comparison_keys)
                   VALUES (%s, %s, %s, %s, %s)""",
                (owner, name, previous[0], report_id, Jsonb(version["keys"])),
            )
    return report_id


def list_history(client_id, limit, before):
    with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            """SELECT id, received_at, triage_status, query_summary,
                      CASE WHEN query_summary IS NULL THEN payload END AS legacy_payload
               FROM query_reports WHERE client_id = %(client)s AND (%(before)s::bigint IS NULL OR id < %(before)s)
               ORDER BY id DESC LIMIT %(limit)s""",
            {"client": client_id, "before": before, "limit": limit + 1},
        ).fetchall()
        more = len(rows) > limit
        reports = rows[:limit]
        for report in reports:
            payload = report.pop("legacy_payload")
            if payload is not None:
                report["query_summary"] = summarize(json.loads(payload)["results"])
        changes = cur.execute(
            """SELECT c.id, c.query_name, c.previous_report_id, c.current_report_id,
                      c.comparison_keys, r.received_at
               FROM query_changes c JOIN query_reports r ON r.id = c.current_report_id
               WHERE c.client_id = %s AND c.current_report_id = ANY(%s)
               ORDER BY c.id DESC""",
            (client_id, [report["id"] for report in reports]),
        ).fetchall()
    return {"reports": reports, "changes": changes, "next_before": reports[-1]["id"] if more else None}


def get_report(client_id, report_id):
    with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(
            "SELECT id, received_at, triage_status, payload FROM query_reports WHERE client_id = %s AND id = %s",
            (client_id, report_id),
        ).fetchone()
    if row is not None:
        row["results"] = json.loads(row.pop("payload"))["results"]
    return row
