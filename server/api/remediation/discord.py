"""Send alert notifications to the configured Discord webhook."""

import logging
import os
from datetime import datetime, timezone

import httpx
from psycopg import Error as DatabaseError

from storage.database import get_setting

logger = logging.getLogger(__name__)

SEVERITY_STYLE = {
    "low": (0x2ECC71, "🟢"),
    "medium": (0xF1C40F, "🟡"),
    "high": (0xE67E22, "🟠"),
    "critical": (0xE74C3C, "🔴"),
}


def notify_discord(title: str, severity: str, hostname: str) -> None:
    """Post a newly saved alert. A webhook outage must not stop remediation."""
    webhook_url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        # Optional integration: no settings lookup or per-alert logging when unconfigured.
        return

    try:
        if not get_setting("discord_notifications_enabled", True):
            return
    except DatabaseError:
        logger.warning("Could not read Discord notification setting; skipping notification")
        return

    level = severity.strip().lower()
    color, icon = SEVERITY_STYLE.get(level, (0x5865F2, "⚪"))
    embed = {
        "title": title[:256],
        "color": color,
        "fields": [
            {"name": "Severity", "value": f"{icon} **{level.upper()}**", "inline": True},
            {"name": "Affected host", "value": f"**{hostname[:1024]}**", "inline": True},
        ],
        "footer": {"text": "Boombox Security Alert"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    try:
        response = httpx.post(
            webhook_url,
            json={"embeds": [embed], "allowed_mentions": {"parse": []}},
            timeout=5.0,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.warning("Discord rejected an alert with HTTP %s", exc.response.status_code)
    except httpx.RequestError as exc:
        # Request exceptions can include the webhook URL, so log only the exception type.
        logger.warning("Could not send Discord alert (%s)", type(exc).__name__)
