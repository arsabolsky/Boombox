"""AI cost tracking. Every AI call adds one row to a small SQLite file.

The file is kept outside the main database, so resetting Boombox never deletes it.
Docker puts it on your computer at ~/.boombox/ai-costs.db (see compose.yaml).
Every Boombox running on this computer writes to the same file.

The costs are estimates: tokens times the prices below.
"""

import os
import sqlite3

COST_FILE = os.getenv("COST_DB_PATH", "/costs/ai-costs.db")

# Dollars per million tokens: (input, output). Update these if prices change.
PRICES = {
    "gpt-6.1-sol": (2.00, 10.00),
    "gpt-6-luna": (0.10, 0.50),
    "gpt-5": (1.25, 10.00),
    "jev": (0.042, 0.0),
    # GitHub Copilot (AI_PROVIDER / TRIAGE_PROVIDER = copilot, saved as "copilot/<model>") is
    # paid in Copilot AI credits from your plan, not here. ai.py records the cost the SDK
    # reports instead (1 credit = $0.01), so these prices are never used.
    "copilot": (0, 0),
}


def open_db():
    os.makedirs(os.path.dirname(COST_FILE), exist_ok=True)
    db = sqlite3.connect(COST_FILE, timeout=10)
    db.execute("""
        CREATE TABLE IF NOT EXISTS ai_usage (
            id INTEGER PRIMARY KEY,
            created_at TEXT DEFAULT (datetime('now')),
            client_id TEXT,
            purpose TEXT,
            model TEXT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            cost_usd REAL
        )
    """)
    return db


def record(purpose, model, input_tokens, output_tokens, client_id=None, cost_usd=None):
    """Save one AI call. purpose is "triage", "fix" or "judge". cost_usd, if given, replaces the estimate."""
    if model.startswith("jev"):
        price_in, price_out = PRICES["jev"]
    else:
        price_in, price_out = PRICES.get(model, (0, 0))
    cost = (input_tokens * price_in + output_tokens * price_out) / 1_000_000
    if cost_usd is not None:
        cost = cost_usd

    try:
        db = open_db()
        db.execute(
            "INSERT INTO ai_usage (client_id, purpose, model, input_tokens, output_tokens, cost_usd) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(client_id), purpose, model, input_tokens, output_tokens, cost),
        )
        db.commit()
        db.close()
    except Exception as e:
        print(f"[usage] couldn't save the cost: {e}")


def summary(days):
    """Totals for the last `days` days, one row per purpose and model."""
    db = open_db()
    rows = db.execute(
        """
        SELECT purpose, model, COUNT(*), SUM(input_tokens), SUM(output_tokens), SUM(cost_usd)
        FROM ai_usage
        WHERE created_at >= datetime('now', ?)
        GROUP BY purpose, model
        ORDER BY SUM(cost_usd) DESC
        """,
        (f"-{days} days",),
    ).fetchall()
    db.close()

    return [
        {"purpose": r[0], "model": r[1], "calls": r[2], "input_tokens": r[3], "output_tokens": r[4], "cost_usd": round(r[5], 6)}
        for r in rows
    ]


def averages(days):
    """Two easy-to-read numbers for the last `days` days:
    - per_fix: what writing one fix costs (OpenAI writing it + the judge). The judge runs
      once per fix, so its number of calls is the number of fixes.
    - triage_per_client_hour: what Jev costs for one client during an hour it was running.
    """
    db = open_db()
    since = f"-{days} days"
    fix_cost, judge_cost, judge_calls, fix_calls = db.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN purpose = 'fix' THEN cost_usd END), 0),
            COALESCE(SUM(CASE WHEN purpose = 'judge' THEN cost_usd END), 0),
            COUNT(CASE WHEN purpose = 'judge' THEN 1 END),
            COUNT(CASE WHEN purpose = 'fix' THEN 1 END)
        FROM ai_usage WHERE created_at >= datetime('now', ?)
        """,
        (since,),
    ).fetchone()
    triage = db.execute(
        """
        SELECT AVG(hour_cost) FROM (
            SELECT SUM(cost_usd) AS hour_cost
            FROM ai_usage
            WHERE purpose = 'triage' AND created_at >= datetime('now', ?)
            GROUP BY client_id, strftime('%Y-%m-%d %H', created_at)
        )
        """,
        (since,),
    ).fetchone()[0]
    db.close()

    fixes = judge_calls or fix_calls  # older runs had no judge
    per_fix = (fix_cost + judge_cost) / fixes if fixes else None
    return {
        "per_fix_usd": round(per_fix, 6) if per_fix is not None else None,
        "triage_per_client_hour_usd": round(triage, 6) if triage is not None else None,
    }
