"""Fix scripts in the database: saving new ones, handing out approved ones.

A fix script goes through these statuses (the remediations table):

    pending_review  ->  approved  ->  executed
                    ->  denied

  - write_and_save_fix()  saves a new one as pending_review (called by /api/v1/results),
                          then asks the LLM judge about it (analysis/judge.py). With
                          auto-approve on, a fix the judge approves (and that passed the
                          automatic checks) is approved right away, by "llm-judge".
  - otherwise a person approves or denies it on the dashboard (dashboard/routes.py)
  - approved_scripts()    hands approved ones to the client and marks them executed
                          (called by /api/v1/poll/remediations)

No repeats: clients send the same results on every poll, and one attack shows up as
several rows (a process, its children, its network connection). So each finding gets a
key, and a finding is skipped if its key already has an open fix script (pending_review
or approved), or if a fix for it is being written right now:

  - processes and connections: the attack's "family", i.e. the top flagged process you
    reach by following flagged parents up. Everything a reverse shell starts shares one
    key, but the walk stops at an unflagged parent (like explorer.exe or sshd), so the
    program that launched an attack is never treated as part of it.
  - anything else (cron jobs, users, ...): the row itself, without pid and parent.

A different attack gets a different key, so it gets its own fix right away. Once a fix
is denied or sent to the client, a problem that's still there gets a new fix.
"""

import hashlib
import json
import threading

from analysis.judge import judge_fix
from analysis.remediation import make_script
from remediation.discord import notify_discord
from schemas import Client, Decision, Finding, QueryResult, Remediation
from storage.database import (
    get_setting,
    insert_event,
    insert_remediation,
    open_fingerprints,
    review_remediation,
    set_judge_result,
    take_approved_remediations,
)

JUDGE_REVIEWER = "llm-judge"  # saved as reviewed_by when the judge approves a fix

SEVERITY = {"malicious": "high", "suspicious": "medium"}

# Fingerprints whose fix is being written right now (OpenAI takes about a minute).
_in_progress: set[str] = set()
_lock = threading.Lock()


def family_key(pid: str, processes: dict, flagged: set) -> str:
    """Follow flagged parents up to the top of the attack and name the family after it."""
    top = processes[pid]
    for _ in range(50):  # a limit, in case bad data lists a process as its own parent
        parent = str(top.get("parent"))
        if parent not in flagged or parent not in processes or parent in ("0", "1"):
            break  # stop at a parent that wasn't flagged, e.g. explorer.exe or sshd
        top = processes[parent]
    text = "family: " + str(top.get("cmdline") or top.get("name"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def attack_processes(start: list[str], processes: dict) -> list[dict]:
    """These processes and all their children, grandchildren, ... (never their parents)."""
    found, todo = set(), list(start)
    while todo:
        pid = todo.pop()
        if pid not in found:
            found.add(pid)
            todo += [child for child, p in processes.items() if str(p.get("parent")) == pid]
    return [processes[pid] for pid in sorted(found, key=int)]


def fingerprint(finding: Finding, processes: dict, flagged: set) -> str:
    """The key for a finding: its process family if it has a known process, else its row."""
    pid = str(finding.row.get("pid", ""))
    if pid in processes:
        return family_key(pid, processes, flagged)
    else:
        row = {k: v for k, v in finding.row.items() if k not in ("pid", "parent")}
        text = json.dumps({"query": finding.query, "row": row}, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def write_and_save_fix(client: Client, decision: Decision, results: list[QueryResult]):
    """Runs after /api/v1/results has answered: write the script and save it for review."""
    processes = {str(r["pid"]): r for q in results if q.name == "processes" for r in q.rows if "pid" in r}
    flagged = {str(f.row.get("pid")) for f in decision.findings if str(f.row.get("pid")) in processes}
    groups: dict[str, list[Finding]] = {}
    for f in decision.findings:
        groups.setdefault(fingerprint(f, processes, flagged), []).append(f)

    with _lock:
        skip = open_fingerprints(client.client_id) | _in_progress
        new = {key: fs for key, fs in groups.items() if key not in skip}
        _in_progress.update(new)

    if not new:
        print(f"{client.hostname}: every finding already has an open fix script, not making another")
        return

    try:
        findings = [f for fs in new.values() for f in fs]
        verdict = "malicious" if any(f.verdict == "malicious" for f in findings) else "suspicious"
        # The attack: flagged processes in the new families, plus everything they started.
        attack = attack_processes([pid for pid in flagged if family_key(pid, processes, flagged) in new], processes)
        fix, problems = make_script(client, findings, results, attack)

        # The database stores each remediation against the event that caused it.
        event_id = insert_event(
            client_id=client.client_id,
            event_type="findings",
            raw_data={
                "verdict": verdict,
                "findings": [f.model_dump() for f in findings],
                "fingerprints": list(new),
            },
        )
        remediation_id = insert_remediation(
            event_id=event_id,
            title=fix.title,
            summary=fix.explanation,
            proposed_script=fix.script,
            severity=SEVERITY[verdict],
        )
        notify_discord(fix.title, SEVERITY[verdict], client.hostname)
        judge(client, findings, attack, fix, problems, remediation_id)
    finally:
        with _lock:
            _in_progress.difference_update(new)


def judge(client: Client, findings: list[Finding], attack: list[dict], fix, problems: list[str], remediation_id: int):
    """Ask the LLM judge about a new fix, save what it said, and auto-approve if allowed."""
    try:
        verdict = judge_fix(client, findings, attack, fix)
    except Exception as e:  # noqa: BLE001  (a failed judge just leaves the fix for a person)
        print(f"{client.hostname}: the judge failed ({e}); fix #{remediation_id} waits for a person")
        return

    reason = f"{verdict.risk} risk. {verdict.reason}"
    if problems and verdict.decision == "approve":
        reason += " (Not auto-approved: the automatic checks still report problems.)"
    set_judge_result(remediation_id, verdict.decision, reason)

    if verdict.decision == "approve" and not problems and get_setting("auto_approve", False):
        review_remediation(remediation_id, "approved", JUDGE_REVIEWER)
        print(f"{client.hostname}: fix #{remediation_id} auto-approved by the judge")
    else:
        print(f"{client.hostname}: judge says {verdict.decision} for fix #{remediation_id}")


def approved_scripts(client: Client) -> list[Remediation]:
    """This client's approved fix scripts. Each one is handed out once, then marked executed."""
    return [
        Remediation(id=remediation_id, script=script)
        for remediation_id, script in take_approved_remediations(client.client_id)
        if script
    ]
