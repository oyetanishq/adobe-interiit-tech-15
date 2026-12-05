"""Move the seed students onto career goals (docs/roadmap/career-goals.md, "Seed students").

Each student in STUDENTS gets the goal closest to the tracks they had, with their extra tracks as add-ons; the rest
keep their id on purpose (an old track id, and "Just the basics" plus a track). Goal ids live in two seed files:
learner_settings.csv (goal_variant_id) and plans.csv (each saved plan's variant_id). Nothing rebuilds a plan whose
goal changed, so for every student whose goal changes the script also adds a new plan version, built on SEED_AS_OF
the way the app would build it, and leaves the earlier versions as history.

The plans are built in a scratch database the script makes on the given Postgres server and drops at the end, never
in the dev database: the seed is loaded there with the new goal ids, each changed student's roadmap is rebuilt and
saved, and the new rows are copied back into plans.csv in the seed's own format (Postgres COPY, UTC times).

    uv run python scripts/seed_goals.py                                   # show the changes
    uv run python scripts/seed_goals.py --apply --server postgresql://postgres:x@127.0.0.1:55432/postgres

Running it again changes nothing: a student already on their new goal, with a plan for it, is skipped.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SEED = ROOT / "data" / "seed" / "public"
SCRATCH_DB = "seed_goals_scratch"
SEED_AS_OF = "2026-12-04"
CREATED_AT = f"{SEED_AS_OF} 08:00:00+00"

# user id: (domain, career goal or None, tracks on top; "<track>@1" is Basics, "@2" Working, none Full)
STUDENTS: dict[int, tuple[str, str | None, list[str]]] = {
    1: ("aiml", "data_scientist", []),
    2: ("sde", "dsa_interview_prep", []),
    3: ("sde", "dsa_interview_prep", ["system_design@1"]),
    4: ("sde", "full_stack_web_developer", []),
    5: ("sde", "backend_developer", ["dsa"]),
    6: ("chemical", "chemical_engineering_core", []),
    7: ("aiml", "llm_engineer", []),
    8: ("cbf", "corporate_finance_analyst", ["investments"]),
    9: ("aiml", "research_ms", ["deep_learning"]),
    10: ("aiml", "data_scientist", ["nlp@1"]),
    12: ("chemical", "process_design_engineer", ["simulation"]),
    13: ("sde", "backend_developer", []),
    14: ("cbf", "management_consulting", []),
    15: ("aiml", "computer_vision_engineer", []),
    16: ("chemical", "reaction_engineer", ["computing@2"]),
    19: ("aiml", "ml_engineer", []),
    # 11 Fatima (aiml:foundations+nlp) and 17 Aditya (sde:foundations+frontend) keep an old track id; 18 Pooja
    # (chemical:foundations+environment) has no environmental goal yet; 20 Rahul (cbf:foundations+personal_finance)
    # is the student who doesn't know their goal yet: Just the basics plus one track
}


def new_ids(kb) -> dict[int, str]:
    from api.roadmap import tracks as T

    out = {}
    for uid, (domain, goal, tracks) in STUDENTS.items():
        gid = T.make_id(kb, domain, tracks, goal=goal)
        if gid not in kb.variants:
            raise SystemExit(f"student {uid}: {gid} is not a goal the catalogue builds")
        kept = set(T.spec(gid).tracks)
        lost = [t.split("@")[0] for t in tracks if t.split("@")[0] not in kept]
        if lost:
            raise SystemExit(f"student {uid}: {goal} already covers {', '.join(lost)}, so it drops out of the id; pick another add-on")
        out[uid] = gid
    return out


def current_ids() -> dict[int, str]:
    out = {}
    for line in (SEED / "learner_settings.csv").read_text().splitlines()[1:]:
        uid, gid = line.split(",", 2)[:2]
        out[int(uid)] = gid
    return out


def write_settings(ids: dict[int, str]) -> None:
    """Only the goal_variant_id field of each line changes: the rest stays byte for byte (NULL and "" differ)."""
    path = SEED / "learner_settings.csv"
    lines = path.read_text().split("\n")
    for i, line in enumerate(lines[1:], 1):
        m = re.match(r"^(\d+),([^,]*),", line)
        if m and int(m.group(1)) in ids:
            lines[i] = f"{m.group(1)},{ids[int(m.group(1))]},{line[m.end():]}"
    path.write_text("\n".join(lines))


def latest_plan_goals() -> dict[int, str]:
    import csv

    csv.field_size_limit(sys.maxsize)
    out: dict[int, tuple[int, str]] = {}
    with (SEED / "plans.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            uid, version = int(r["user_id"]), int(r["version"])
            m = re.search(r'"variant_id": "([^"]*)"', r["plan"])
            if uid not in out or version > out[uid][0]:
                out[uid] = (version, m.group(1) if m else "")
    return {uid: v for uid, (_, v) in out.items()}


def scratch_url(server: str) -> str:
    return f"{server.rsplit('/', 1)[0]}/{SCRATCH_DB}"


def rebuild_plans(server: str, users: dict[int, str], names: dict[int, str]) -> str:
    """The new plan rows, as COPY writes them (header left out), built in a scratch database. main() points the app's
    settings at it before anything of the app is imported (they are read once and cached); this checks it again
    before the first write."""
    import psycopg

    from api.config import get_settings

    if get_settings().database_url != scratch_url(server):
        raise SystemExit("the app is not pointed at the scratch database; stopping before any write")
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {SCRATCH_DB}")
        admin.execute(f"CREATE DATABASE {SCRATCH_DB}")
    try:
        from datetime import date

        from api import engine, seed
        from api.db import connect
        from api.migrate import run_migrations

        with connect() as db:
            if db.execute("SELECT current_database() AS d").fetchone()["d"] != SCRATCH_DB:
                raise SystemExit("connected to a database other than the scratch one; stopping before any write")
        run_migrations()
        with connect() as db:
            seed.load(db, today=date.fromisoformat(SEED_AS_OF))
            for uid in sorted(users):
                plan = engine.build(db, uid)
                engine.save_plan(db, uid, plan, f"Goal set to {names[uid]}")
                s = engine.settings_row(db, uid)
                print(f"  {uid:>2}: {plan['variant_id']}  status {plan['status']}, finish {plan['summary'].get('finish_date')}, target {s['hard_date']}")
            db.execute("UPDATE plans SET created_at = %s WHERE reason LIKE 'Goal set to %%'", (CREATED_AT,))
            db.execute("SET TIME ZONE 'UTC'")
            out = io.StringIO()
            with db.cursor().copy(
                "COPY (SELECT user_id, version, plan, fingerprint, reason, created_at FROM plans WHERE reason LIKE 'Goal set to %' "
                "ORDER BY user_id, version) TO STDOUT WITH (FORMAT csv)"
            ) as copy:
                for chunk in copy:
                    out.write(bytes(chunk).decode("utf-8"))
            return out.getvalue()
    finally:
        with psycopg.connect(server, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {SCRATCH_DB} WITH (FORCE)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="write learner_settings.csv and plans.csv (without it, only show the changes)")
    ap.add_argument("--server", help="a throwaway Postgres server to make the scratch database on (needed with --apply)")
    ap.add_argument("--redis", default="redis://127.0.0.1:56379/0")
    a = ap.parse_args()
    if a.apply and not a.server:
        raise SystemExit("--apply needs --server: a throwaway Postgres the script can make a scratch database on")
    os.environ.setdefault("APP_TODAY", SEED_AS_OF)  # plans start on the day the seed files were written
    if a.apply:
        # before the first import of the app: its settings (and the Redis client) are read once, at import
        os.environ["DATABASE_URL"] = scratch_url(a.server)
        os.environ["REDIS_URL"] = a.redis
    sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))
    from api.engine import kb

    k = kb()
    want = new_ids(k)
    now = current_ids()
    plans = latest_plan_goals()
    names = {uid: k.variants[gid].name for uid, gid in want.items()}
    change = {uid: gid for uid, gid in want.items() if now.get(uid) != gid or plans.get(uid) != gid}
    for uid in sorted(now):
        mark = f"-> {want[uid]}" if uid in change else ("(already)" if uid in want else "(kept)")
        print(f"{uid:>2} {now[uid]:<48} {mark}")
    if not change:
        print("Nothing to change.")
        return
    if not a.apply:
        print(f"\n{len(change)} students would change. Run with --apply --server <url> to write the seed.")
        return
    write_settings({uid: gid for uid, gid in change.items() if now.get(uid) != gid})
    print("\nBuilding the new plans:")
    rows = rebuild_plans(a.server, change, names)
    path = SEED / "plans.csv"
    text = path.read_text()
    path.write_text(text + ("" if text.endswith("\n") else "\n") + rows)
    print(f"\nWrote learner_settings.csv and {rows.count(chr(10))} new rows in plans.csv.")


if __name__ == "__main__":
    main()
