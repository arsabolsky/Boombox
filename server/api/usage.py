"""Simple AI cost tracking: one row in the ai_usage table per AI call.

Costs are ESTIMATES: tokens times the prices below (dollars per million tokens).
Prices change, so check the providers' pricing pages now and then. A model that isn't
listed is recorded with a cost of 0 and a warning in the log.

See the totals on the dashboard (Dashboard page, "AI cost") or GET /api/v1/usage.
"""

from storage.database import insert_usage

PRICES = {  # model: (input, output) dollars per million tokens
    "gpt-6.1-sol": (2.00, 10.00),
    "gpt-6-luna": (0.10, 0.50),
    "gpt-5": (1.25, 10.00),
    "jev": (0.042, 0.0),  # every Jev model (jev-latest, ...)
}


def price_for(model: str) -> tuple[float, float] | None:
    if model.startswith("jev"):
        return PRICES["jev"]
    return PRICES.get(model)


def record(purpose: str, model: str, input_tokens: int, output_tokens: int, client_id: str | None = None) -> float:
    """Save one AI call (purpose: triage, fix or judge) and return its estimated cost.
    Never raises: cost tracking must not break the pipeline."""
    price = price_for(model)
    if price is None:
        print(f"[usage] no price for model {model!r}; add it to PRICES in usage.py. Recording $0.")
        price = (0.0, 0.0)
    cost = (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000
    try:
        insert_usage(client_id, purpose, model, input_tokens, output_tokens, cost)
    except Exception as e:  # noqa: BLE001
        print(f"[usage] couldn't save usage: {e}")
    return cost
