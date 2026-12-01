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


def record(purpose, model, input_tokens, output_tokens, client_id=None):
    """Save one AI call. purpose is "triage", "fix" or "judge"."""
    if model.startswith("jev"):
        price_in, price_out = PRICES["jev"]
    else:
        price_in, price_out = PRICES.get(model, (0, 0))
    cost = (input_tokens * price_in + output_tokens * price_out) / 1_000_000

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
