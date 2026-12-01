"""What the student allows Kibo to keep or do (strategy B17, handoff F-082).

Three scopes, one row each in `user_consents` (migration 0028). A row is the student's explicit choice, made on
"What Kibo knows" → Privacy & data; a missing row means the scope's default:

- memory (default: granted). My Buddy writes long-term memory from chats. It existed before consent scopes, so it
  stays on until the student turns it off. Off: nothing new is written (api/memory/consolidate.py checks first), and
  the page offers to clear what is already kept (the existing "Clear buddy memory", chat.forget).
- proactive (default: granted). My Buddy may speak first in the bell. Off: no new buddy notes (proactive.py asks
  `allowed(db, uid, "proactive")`).
- mood (default: granted for 30 days only). Check-in moods and notes are kept for MOOD_DEFAULT_DAYS, then blanked by
  `apply_mood_retention`. Kept longer only when the student grants it explicitly. Off: new check-ins save no mood or
  note, and the ones already kept are blanked.

Consent is never inferred from engagement (F-082): only `set_scope`, called from the student's own toggle, writes a
row. Using a feature, answering the buddy or saving a check-in never does. A = 1 only when a scope is granted and
not revoked; when it is not, the data is not taken in at all.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

import psycopg
from psycopg.rows import DictRow

Conn = psycopg.Connection[DictRow]

Scope = Literal["memory", "proactive", "mood"]
SCOPES: tuple[Scope, ...] = ("memory", "proactive", "mood")
DEFAULTS: dict[str, bool] = {"memory": True, "proactive": True, "mood": True}
MOOD_DEFAULT_DAYS = 30

EXPLAIN: dict[str, dict[str, str]] = {
    "memory": {
        "label": "Long-term buddy memory",
        "on": "My Buddy keeps short notes from your chats (what you're working towards, what helps you) so it doesn't ask again.",
        "off": "My Buddy forgets each chat when it ends. Nothing new is noted. Notes it already has stay until you clear them.",
        "default": "On unless you turn it off.",
    },
    "proactive": {
        "label": "My Buddy speaks first",
        "on": "My Buddy can leave you a short note in the bell: a nudge, a question or a suggestion.",
        "off": "My Buddy only answers when you open a chat. No notes in the bell from it.",
        "default": "On unless you turn it off.",
    },
    "mood": {
        "label": "Keep check-in moods",
        "on": "Your evening check-in moods and notes are kept, so My Buddy can spot patterns over months.",
        "off": "Check-ins save what you did, not how you felt. Moods and notes already kept are blanked.",
        "default": f"Kept for {MOOD_DEFAULT_DAYS} days, then blanked, unless you turn this on.",
    },
}


def _rows(db: Conn, uid: int) -> dict[str, dict[str, Any]]:
    return {r["scope"]: r for r in db.execute("SELECT scope, granted, updated_at FROM user_consents WHERE user_id = %s", (uid,)).fetchall()}


def allowed(db: Conn, uid: int, scope: Scope) -> bool:
    """May Kibo use this scope for this student now? The explicit choice if there is one, else the default.

    For mood this is "may a new check-in keep its mood and note"; how long they are kept is `mood_retention_days`.
    """
    if scope not in DEFAULTS:
        raise ValueError(f"unknown consent scope {scope!r}")
    row = db.execute("SELECT granted FROM user_consents WHERE user_id = %s AND scope = %s", (uid, scope)).fetchone()
    return DEFAULTS[scope] if row is None else bool(row["granted"])


def mood_retention_days(granted: bool | None) -> int | None:
    """How long check-in moods and notes are kept: forever (None) when granted explicitly, MOOD_DEFAULT_DAYS by
    default (no row), not at all (0) when turned off."""
    if granted is None:
        return MOOD_DEFAULT_DAYS
    return None if granted else 0


def mood_cutoff(today: date, granted: bool | None) -> date | None:
    """Check-ins on days before this lose their mood and note; None keeps them all."""
    days = mood_retention_days(granted)
    return None if days is None else today - timedelta(days=days - 1) if days else today + timedelta(days=1)


def apply_mood_retention(db: Conn, uid: int, today: date) -> int:
    """Blank the moods and notes of check-ins older than the retention window. Cheap (one indexed UPDATE that
    touches only rows still holding a mood or note), so it runs on each dashboard load and each check-in; a
    periodic job may call it too. Returns how many check-ins were blanked."""
    row = db.execute("SELECT granted FROM user_consents WHERE user_id = %s AND scope = 'mood'", (uid,)).fetchone()
    cutoff = mood_cutoff(today, None if row is None else bool(row["granted"]))
    if cutoff is None:
        return 0
    cur = db.execute(
        "UPDATE check_ins SET mood = NULL, note = '' WHERE user_id = %s AND day < %s AND (mood IS NOT NULL OR note <> '')",
        (uid, cutoff),
    )
    return cur.rowcount or 0


def scopes(db: Conn, uid: int) -> list[dict[str, Any]]:
    """Each scope as the Privacy & data group shows it: on or off, whether that is the default, and when chosen."""
    rows = _rows(db, uid)
    out = []
    for scope in SCOPES:
        r = rows.get(scope)
        out.append(
            {
                "scope": scope,
                "granted": DEFAULTS[scope] if r is None else bool(r["granted"]),
                "explicit": r is not None,
                "updated_at": r["updated_at"].isoformat() if r else None,
                **({"retention_days": mood_retention_days(None if r is None else bool(r["granted"]))} if scope == "mood" else {}),
                **EXPLAIN[scope],
            }
        )
    return out


def set_scope(db: Conn, uid: int, scope: Scope, granted: bool) -> None:
    """The student's explicit choice. The only writer of user_consents: never call it from engagement."""
    if scope not in DEFAULTS:
        raise ValueError(f"unknown consent scope {scope!r}")
    db.execute(
        """
        INSERT INTO user_consents (user_id, scope, granted, updated_at) VALUES (%s, %s, %s, now())
        ON CONFLICT (user_id, scope) DO UPDATE SET granted = EXCLUDED.granted, updated_at = now()
        """,
        (uid, scope, granted),
    )
