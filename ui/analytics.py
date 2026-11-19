"""Privacy-safe usage counters (+ optional Umami script config).

Only event names and categories are stored — never emails, IP addresses, questions or dollar amounts.
(Split out of the removed ui/auth.py on 2026-11-17 when sign-in was taken out of the app.)
"""
from datetime import datetime, timezone
from pathlib import Path

import config
from storage import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS analytics_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_name TEXT NOT NULL,
  category TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


def _ensure_table(root: Path | None = None) -> None:
    with db.session(root) as conn:
        conn.executescript(SCHEMA)


def umami_configured() -> bool:
    return bool(config.UMAMI_WEBSITE_ID and config.UMAMI_SCRIPT_URL)


def track_event(event_name: str, category: str = "general", root: Path | None = None) -> None:
    """Record one non-personal product event (name + category only)."""
    _ensure_table(root)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.session(root) as conn:
        conn.execute(
            "INSERT INTO analytics_events (event_name, category, created_at) VALUES (?,?,?)",
            (str(event_name or "event")[:60], str(category or "general")[:60], now),
        )


def analytics_summary(root: Path | None = None) -> dict:
    """Aggregated counts for the /admin page."""
    _ensure_table(root)
    with db.session(root) as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM analytics_events").fetchone()["n"]
        by_event = conn.execute(
            "SELECT event_name, COUNT(*) AS count FROM analytics_events GROUP BY event_name ORDER BY count DESC LIMIT 12"
        ).fetchall()
        by_cat = conn.execute(
            "SELECT category, COUNT(*) AS count FROM analytics_events GROUP BY category ORDER BY count DESC LIMIT 10"
        ).fetchall()
    return {
        "umami_configured": umami_configured(),
        "umami_script_url": config.UMAMI_SCRIPT_URL,
        "umami_website_id": config.UMAMI_WEBSITE_ID,
        "total_events": total,
        "by_event": [dict(r) for r in by_event],
        "by_category": [dict(r) for r in by_cat],
    }
