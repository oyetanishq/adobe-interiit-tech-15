"""Sample Study Circles for the dev database (docs/study-circles.md, "Sample data"). Not a migration: it never
runs on its own, only when someone types it.

    uv run python scripts/seed_circles.py           # add the samples (safe to run again)
    uv run python scripts/seed_circles.py --remove  # remove exactly what it added

It uses the six seeded students (data/seed/students.csv) and adds four circles, a few messages, doubts and links,
some "can help with" items, and one invitation for Diya. A circle counts as a sample when its name and owner
match the list below; nothing else is touched.
"""

from __future__ import annotations

import sys
from datetime import timedelta
from typing import Any

from api.db import connect, redis_client

ME = "diya.raghavan@mycollege.edu"

CIRCLES: list[dict[str, Any]] = [
    {
        "name": "DSA before placements",
        "about": "Two problems a day and one mock a week until the placement season. We explain, not just paste code.",
        "goal": "career", "size": 5, "visibility": "open", "color": 0,
        "owner": "kabir.singh@mycollege.edu", "members": [ME, "rohan.das@mycollege.edu"],
        "posts": [
            ("kabir.singh@mycollege.edu", 50, "Welcome in! Plan for this week: arrays and hashing. Post a doubt here whenever you're stuck for more than 20 minutes.", False, None, False, []),
            ("rohan.das@mycollege.edu", 30, "Why is a lookup in a Python dict O(1) on average but O(n) in the worst case? What makes the worst case happen?", True, "topic:dsa.hashing", True, [
                ("kabir.singh@mycollege.edu", "Collisions. If many keys land in the same bucket, a lookup walks through all of them. A good hash and resizing keep buckets short, so on average it's constant."),
                (ME, "Python also resizes the table when it's about two-thirds full, which is why inserts stay O(1) amortised."),
                ("rohan.das@mycollege.edu", "That makes sense now, thanks both!"),
            ]),
            (ME, 8, "Shared a sheet of 15 two-pointer problems in the library, sorted from easy to hard.", False, None, False, []),
            ("kabir.singh@mycollege.edu", 5, "How do I tell when a problem needs DP instead of greedy? I keep picking greedy and failing a hidden test.", True, "topic:dsa.dynamic_programming", False, [
                (ME, "Try to find a counter-example to the greedy choice on a tiny input first. If you find one, it usually needs DP."),
            ]),
            ("rohan.das@mycollege.edu", 1, "Mock interview on Saturday at 6? I can be the interviewer this time.", False, None, False, []),
        ],
        "links": [
            (ME, "Two-pointer problem sheet", "https://docs.google.com/spreadsheets/d/two-pointer-sheet", "revision", "topic:dsa.arrays_linked_lists", "15 problems, easy to hard, with the pattern for each."),
            ("kabir.singh@mycollege.edu", "Big-O cheat sheet", "https://www.bigocheatsheet.com/", "notes", "topic:dsa.complexity", ""),
            ("rohan.das@mycollege.edu", "Graph algorithms, visualised", "https://visualgo.net/en/dfsbfs", "video", "topic:dsa.graphs", "Step through BFS and DFS one node at a time."),
        ],
    },
    {
        "name": "Sem 5 core, together",
        "about": "Heat and mass transfer, reaction engineering and thermo, worked problem by problem before the end-sems.",
        "goal": "academic", "size": 4, "visibility": "open", "color": 2,
        "owner": "sana.qureshi@mycollege.edu", "members": ["aarav.mehta@mycollege.edu"],
        "posts": [
            ("sana.qureshi@mycollege.edu", 20, "Let's each bring one past-paper question to every meet-up.", False, None, False, []),
        ],
        "links": [],
    },
    {
        "name": "Projects after class",
        "about": "Small web and data projects for our portfolios. Weekly demo, honest feedback.",
        "goal": "project", "size": 5, "visibility": "open", "color": 4,
        "owner": "meera.iyer@mycollege.edu", "members": ["rohan.das@mycollege.edu"],
        "posts": [
            ("meera.iyer@mycollege.edu", 70, "Demo day is every Sunday. Show what you built, even if it's half done.", False, None, False, []),
        ],
        "links": [],
    },
    {
        "name": "Quiet revision room",
        "about": "Low-key revision for the core courses. No pressure, just company.",
        "goal": "both", "size": 4, "visibility": "private", "color": 3,
        "owner": "meera.iyer@mycollege.edu", "members": ["kabir.singh@mycollege.edu"],
        "invite": ME,
        "posts": [],
        "links": [],
    },
]

# Extra "can help with" items, so Skill Exchange has something to pair before anyone has mastered a topic
SKILLS = [
    ("kabir.singh@mycollege.edu", "topic:dsa.hashing", "offer"),
    ("kabir.singh@mycollege.edu", "topic:dsa.graphs", "offer"),
    ("kabir.singh@mycollege.edu", "topic:dsa.dynamic_programming", "need"),
    ("rohan.das@mycollege.edu", "topic:dsa.arrays_linked_lists", "need"),
    ("rohan.das@mycollege.edu", "topic:programming.functions_recursion", "offer"),
    ("meera.iyer@mycollege.edu", "topic:dsa.trees_bst", "offer"),
    ("meera.iyer@mycollege.edu", "topic:dsa.sorting_searching", "offer"),
    ("sana.qureshi@mycollege.edu", "topic:dsa.dynamic_programming", "offer"),
    ("aarav.mehta@mycollege.edu", "topic:dsa.heaps_priority_queues", "offer"),
    (ME, "topic:dsa.arrays_linked_lists", "offer"),
    (ME, "topic:dsa.dynamic_programming", "offer"),
    (ME, "topic:dsa.graphs", "need"),
]


def main(remove: bool) -> None:
    with connect() as db:
        ids = {r["email"]: r["id"] for r in db.execute("SELECT id, email FROM users").fetchall()}
        missing = {e for spec in CIRCLES for e in [spec["owner"], *spec["members"]] if e not in ids}
        if missing:
            sys.exit(f"Seeded students missing: {', '.join(sorted(missing))}")

        def existing(spec: dict[str, Any]) -> int | None:
            r = db.execute(
                "SELECT ci.id FROM circles ci JOIN circle_members m ON m.circle_id = ci.id AND m.role = 'owner' WHERE ci.name = %s AND m.user_id = %s",
                (spec["name"], ids[spec["owner"]]),
            ).fetchone()
            return r["id"] if r else None

        with db.transaction():
            if remove:
                for spec in CIRCLES:
                    if (cid := existing(spec)) is not None:
                        db.execute("DELETE FROM circles WHERE id = %s", (cid,))
                        print("removed", spec["name"])
                for email, key, side in SKILLS:
                    db.execute("DELETE FROM circle_skill_overrides WHERE user_id = %s AND item = %s AND side = %s AND action = 'add'", (ids[email], key, side))
            else:
                for spec in CIRCLES:
                    if existing(spec) is not None:
                        print("already there:", spec["name"])
                        continue
                    cid = db.execute(
                        "INSERT INTO circles (name, about, goal, size, visibility, color, created_at) VALUES (%s, %s, %s, %s, %s, %s, now() - interval '3 days') RETURNING id",
                        (spec["name"], spec["about"], spec["goal"], spec["size"], spec["visibility"], spec["color"]),
                    ).fetchone()["id"]
                    for n, email in enumerate([spec["owner"], *spec["members"]]):
                        db.execute(
                            "INSERT INTO circle_members (circle_id, user_id, role, joined_at) VALUES (%s, %s, %s, now() - interval '3 days' + %s)",
                            (cid, ids[email], "owner" if n == 0 else "member", timedelta(minutes=n)),
                        )
                    if spec.get("invite"):
                        db.execute(
                            "INSERT INTO circle_invites (circle_id, user_id, invited_by) VALUES (%s, %s, %s)",
                            (cid, ids[spec["invite"]], ids[spec["owner"]]),
                        )
                    for author, hours_ago, body, doubt, topic, solved, replies in spec["posts"]:
                        at = timedelta(hours=hours_ago)
                        pid = db.execute(
                            """INSERT INTO circle_posts (circle_id, author_id, body, doubt, topic, created_at, solved_at, solved_by)
                               VALUES (%s, %s, %s, %s, %s, now() - %s, CASE WHEN %s THEN now() - %s + interval '2 hours' END, CASE WHEN %s THEN %s::bigint END)
                               RETURNING id""",
                            (cid, ids[author], body, doubt, topic, at, solved, at, solved, ids[author]),
                        ).fetchone()["id"]
                        for k, (who, text) in enumerate(replies, start=1):
                            db.execute(
                                "INSERT INTO circle_posts (circle_id, author_id, parent_id, body, created_at) VALUES (%s, %s, %s, %s, now() - %s + %s)",
                                (cid, ids[who], pid, text, at, timedelta(minutes=20 * k)),
                            )
                    for author, title, url, kind, topic, note in spec["links"]:
                        db.execute(
                            "INSERT INTO circle_links (circle_id, author_id, title, url, kind, topic, note) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                            (cid, ids[author], title, url, kind, topic, note),
                        )
                    print("added", spec["name"])
                for email, key, side in SKILLS:
                    db.execute(
                        "INSERT INTO circle_skill_overrides (user_id, item, side, action) VALUES (%s, %s, %s, 'add') ON CONFLICT DO NOTHING",
                        (ids[email], key, side),
                    )
        for email in {e for e, _, _ in SKILLS}:
            redis_client.delete(f"circles:skills:{ids[email]}")


if __name__ == "__main__":
    main(remove="--remove" in sys.argv[1:])
