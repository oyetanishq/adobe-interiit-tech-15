"""Profile & settings' "Delete profile": the student goes back to how they were before onboarding.

Kept: the login (users row: email, password, name, role) and the academic record the admin loaded (students and
student_courses). Everything else that is the student's goes: roadmap, settings, answers, mastery, chats and the
buddy's memory, notifications, saved opportunities, the profile photo and Study Circles (they leave each circle the
way "Leave" does, so an owned circle passes to its longest-standing member, and their posts and links are deleted).

The tables are found from the database's foreign keys to users, so a table added later is cleared too without
changing this file.
"""

from __future__ import annotations

from typing import Any

from api.db import redis_client
from api.engine import Conn

KEEP = {("public", "students")}  # the academic record (student_courses hangs off students)
# Rows that point at the student but belong to someone else: reports (kept for moderation) and other students'
# blocks of this student
LEAVE = {("public", "circle_reports", "reporter_id"), ("public", "circle_reports", "subject_id"), ("public", "circle_blocks", "blocked_id")}

def _user_columns(db: Conn) -> list[dict[str, Any]]:
    """Every (schema, table, column) with a foreign key to users.id, and what happens to it on delete."""
    return db.execute(
        """
        SELECT kcu.table_schema AS schema, kcu.table_name AS tbl, kcu.column_name AS col, rc.delete_rule AS rule
        FROM information_schema.referential_constraints rc
        JOIN information_schema.key_column_usage kcu
          ON kcu.constraint_name = rc.constraint_name AND kcu.constraint_schema = rc.constraint_schema
        JOIN information_schema.constraint_column_usage ccu
          ON ccu.constraint_name = rc.constraint_name AND ccu.constraint_schema = rc.constraint_schema
        WHERE ccu.table_name = 'users' AND ccu.column_name = 'id'
        ORDER BY 1, 2, 3
        """
    ).fetchall()

def reset_profile(db: Conn, user_id: int) -> list[int]:
    """Clear the student's data and mark them not onboarded. Returns the circles they left (to tell their members)."""
    from api.routes.circles import _drop_member  # the same hand-over rules as "Leave"

    left = [r["circle_id"] for r in db.execute("SELECT circle_id FROM circle_members WHERE user_id = %s", (user_id,)).fetchall()]
    with db.transaction():
        for circle_id in left:
            _drop_member(db, circle_id, user_id)
        for r in _user_columns(db):
            if (r["schema"], r["tbl"]) in KEEP or (r["schema"], r["tbl"], r["col"]) in LEAVE:
                continue
            table = f'"{r["schema"]}"."{r["tbl"]}"'
            if r["rule"] == "SET NULL" and r["tbl"] == "circle_posts" and r["col"] == "solved_by":
                # someone else's question the student marked solved: the question stays, the mark goes
                db.execute(f'UPDATE {table} SET "{r["col"]}" = NULL WHERE "{r["col"]}" = %s', (user_id,))  # noqa: S608 - names from the catalogue
            else:
                # their own rows, and what they wrote or sent in circles (posts, links, invites)
                db.execute(f'DELETE FROM {table} WHERE "{r["col"]}" = %s', (user_id,))  # noqa: S608 - names from the catalogue
        db.execute("UPDATE users SET onboarded_at = NULL, buddy = DEFAULT WHERE id = %s", (user_id,))
    redis_client.delete(f"circles:skills:{user_id}")
    return left
