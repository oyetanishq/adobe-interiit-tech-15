"""Plan Validity Rate (P1) and the three-levels requirement, measured on the real engine and knowledge base.

Every seeded academic record (data/seed/public: programme, semester, honours, electives, grades, retakes) is
paired with every career goal at three levels of shown skill, so the profiles are not hand-tuned for a few personas:

    beginner      no counted answers
    intermediate  the first 35% of the goal's topics (in the order the beginner's roadmap studies them) mastered,
                  the next two answered wrong three times
    strong        the first 70% mastered, the next one answered wrong three times

"Mastered" is four right MCQs, a passed written answer and a passed hands-on task, 10 to 40 days ago, so the
engine's own rules decide (the evidence filter of api/answers.py is not in play: these are counted answers).
The week, the target date, a break and whether courses are planned vary per profile from a seeded generator.

For each profile it builds the roadmap (build_plan, mode full) and runs the independent verifier (verify.py). Then,
for the roadmaps that do not fit, a second phase builds the keep-the-date roadmap (CP-SAT) and the ways out, each
profile within --limit seconds (a worker past it is killed and the profile counted as a timeout):

    P1              plans with no verifier problem, over plans built                         target 100%
    fits            plans that fit by the target date; for the others the compress preview (keep the date) and
                    the "more minutes" / "later date" options are built, and the compress preview verified too
    deterministic   the same roadmap (fingerprint) when the event log is given in reverse order   target 100%
    distinct        per record and goal, beginner > intermediate > strong in goal minutes, three different
                    roadmaps                                                                  target 100%
    redundant       planned goal minutes on topics the state already counts as mastered, re-checks excepted
                                                                                              target 0

No database, no model. Run from apps/api:

    QUESTIONS_SOURCE=seed uv run python scripts/eval_plans.py [--students N] [--goals N] [--workers N] [--out result.json]

Exits 1 when a target is missed.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

os.environ.setdefault("QUESTIONS_SOURCE", "seed")  # the bank from its files: no database
os.environ.setdefault("LLM_MODEL", "")

from api.config import get_settings  # noqa: E402
from api.engine import kb  # noqa: E402
from api.roadmap.build import build_plan  # noqa: E402
from api.roadmap.daycap import PAUSE_DEFAULT  # noqa: E402
from api.roadmap.replan import fit_options  # noqa: E402
from api.roadmap.state import build_state  # noqa: E402
from api.roadmap.verify import verify  # noqa: E402
from api.seedfiles import read_csv  # noqa: E402

TODAY = date(2026, 12, 7)  # a Monday inside the seed calendar; fixed so a re-run gives the same numbers
LEVELS = {"beginner": (0.0, 0), "intermediate": (0.35, 2), "strong": (0.70, 1)}  # share mastered, topics answered wrong
WEEKDAY = [30, 60, 90, 120, 180]
WEEKEND = [60, 120, 180, 240, 300]
MONTHS = [6, 9, 12, 18, 24]


def records() -> list[dict[str, Any]]:
    """The seed's academic records in the engine's profile shape (as api.engine.academic_profile reads them)."""
    seed = Path(get_settings().seed_dir) / "public"
    known = kb().courses
    rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in read_csv(seed / "student_courses.csv"):
        rows[r["student_id"]].append(r)
    out = []
    for s in read_csv(seed / "students.csv"):
        sem = int(s["current_semester"])
        grades: dict[str, str] = {}
        electives: dict[str, str] = {}
        mine = sorted(rows[s["user_id"]], key=lambda r: (int(r["attempt"] or 1), int(r["semester"])))
        for r in mine:
            if r["grade"]:
                grades[r["course_id"]] = r["grade"]
            if r["slot_id"]:
                electives[r["slot_id"]] = r["course_id"]
        retakes = sorted({
            r["course_id"] for r in mine
            if int(r["semester"]) == sem and not r["grade"] and not r["slot_id"] and r["course_id"] in known and known[r["course_id"]].semester != sem
        })
        out.append({
            "student_id": s["user_id"], "roll_no": s["roll_no"], "programme": s["programme_id"], "semester": sem, "honours": s["honours"] == "t",
            "electives": {k: v for k, v in electives.items() if k in known and v in known},
            "grades": {k: v for k, v in grades.items() if k in known},
            **({"retakes": retakes} if retakes else {}),
        })
    return out


def career_goals() -> list[str]:
    return sorted(v for v in kb().variants if ":@" in v)


def settings_for(rec: dict[str, Any], goal: str) -> dict[str, Any]:
    """The student's week, date, break and course choice: seeded by roll number and goal, the same for all levels."""
    rng = random.Random(f"{rec['roll_no']}|{goal}")
    wd, we = rng.choice(WEEKDAY), rng.choice(WEEKEND)
    hard = TODAY + timedelta(days=round(30.4 * rng.choice(MONTHS)))
    breaks = []
    if rng.random() < 0.3:
        start = TODAY + timedelta(days=rng.randint(10, 120))
        breaks.append({"from": start.isoformat(), "to": (start + timedelta(days=rng.randint(2, 7))).isoformat(), "reason": "own break"})
    return {
        "hours": {"weekday_minutes": [wd] * 5 + [we] * 2},
        "breaks": breaks,
        "exam_pause": dict(PAUSE_DEFAULT),
        "include_semester": rng.random() < 0.9,
        "extra_tasks": [],
        "goal": {"variant_id": goal, "hard_date": hard.isoformat()},
    }


def mastered(topic: str, at: datetime) -> list[dict[str, Any]]:
    evs = [{"type": "answer", "topic_id": topic, "kind": "mcq", "correct": True, "source": "check"} for _ in range(4)]
    evs += [{"type": "answer", "topic_id": topic, "kind": "written", "correct": True, "score": 1.0, "source": "check"},
            {"type": "answer", "topic_id": topic, "kind": "practical", "correct": True, "score": 1.0, "source": "check"}]
    return [{**e, "at": (at + timedelta(minutes=i)).isoformat(), "seq": i, "question_id": f"{topic}:{i}"} for i, e in enumerate(evs)]


def weak(topic: str, at: datetime) -> list[dict[str, Any]]:
    return [{"type": "answer", "topic_id": topic, "kind": "mcq", "correct": False, "source": "check", "at": (at + timedelta(minutes=i)).isoformat(),
             "seq": i, "question_id": f"{topic}:w{i}"} for i in range(3)]


def level_events(order: list[str], level: str, rng: random.Random) -> list[dict[str, Any]]:
    share, wrong = LEVELS[level]
    n = round(share * len(order))
    start = datetime.combine(TODAY, datetime.min.time()) - timedelta(days=40)
    evs: list[dict[str, Any]] = []
    for t in order[:n]:
        evs += mastered(t, start + timedelta(days=rng.randint(0, 30), hours=rng.randint(8, 20)))
    for t in order[n:n + wrong]:
        evs += weak(t, start + timedelta(days=rng.randint(0, 30), hours=rng.randint(8, 20)))
    return evs


def topic_order(plan: dict[str, Any]) -> list[str]:
    """The goal topics in the order the roadmap studies them: placed work first, then what did not fit by the date."""
    seen: list[str] = []
    placed = [e for day in plan["days"] for e in day["entries"]]
    for e in placed + list(plan["unplaced"]):
        if e["kind"] == "goal" and e.get("topic_id") and e["topic_id"] not in seen:
            seen.append(e["topic_id"])
    return seen


def redundant_minutes(plan: dict[str, Any], profile: dict[str, Any], events: list[dict[str, Any]]) -> int:
    """Goal minutes on work the student has already done: a module they finished, or one at or below the level they
    have shown on its topic (2 when mastered, 3 with a hands-on pass: a level-4 module of a mastered topic is new
    work). verify.py checks the same rule its own way; this is a second count over the placed days. A bridge review
    (a module of kind "review": a weak topic's prerequisite is reviewed first) is by design, so it is not counted."""
    st = build_state(kb(), profile, events)
    total = 0
    for day in plan["days"]:
        for e in day["entries"]:
            mid = e.get("module_id") or ""
            if e["kind"] != "goal" or mid not in kb().modules or (plan["modules"].get(mid) or {}).get("kind") == "review":
                continue
            m = kb().modules[mid]
            if mid in st.finished_at or st.planned_level(m.topic_id) >= m.level:
                total += int(e["minutes"])
    return total


def one(args: tuple[dict[str, Any], str]) -> list[dict[str, Any]]:
    """The three levels of one record and goal."""
    rec, goal = args
    base = {**rec, **settings_for(rec, goal)}
    out = []
    try:
        first = build_plan(kb(), base, [], TODAY)
    except Exception as exc:  # noqa: BLE001 - a named KB error is a result here, not a crash
        return [{"roll_no": rec["roll_no"], "goal": goal, "level": lv, "error": f"{type(exc).__name__}: {exc}"} for lv in LEVELS]
    order = topic_order(first)
    for lv in LEVELS:
        rng = random.Random(f"{rec['roll_no']}|{goal}|{lv}")
        evs = level_events(order, lv, rng)
        row: dict[str, Any] = {"roll_no": rec["roll_no"], "programme": rec["programme"], "semester": rec["semester"], "goal": goal, "level": lv,
                               "weekday_minutes": base["hours"]["weekday_minutes"][0], "include_semester": base["include_semester"]}
        try:
            plan = first if lv == "beginner" else build_plan(kb(), base, evs, TODAY)
            problems = verify(kb(), base, evs, plan)
            again = build_plan(kb(), base, list(reversed(evs)), TODAY)
            row.update(status=plan["status"], problems=problems, goal_minutes=plan["summary"]["goal_minutes"], fingerprint=plan["fingerprint"],
                       deterministic=again["fingerprint"] == plan["fingerprint"], redundant=redundant_minutes(plan, base, evs))
            if plan["status"] != "fits":
                row["shortfall"] = plan["summary"]["shortfall_minutes"]
        except Exception as exc:  # noqa: BLE001
            row["error"] = f"{type(exc).__name__}: {exc}"
        out.append(row)
    return out


# ---------------------------------------------------------------- phase 2: the ways out, for roadmaps that do not fit
# The keep-the-date roadmap runs CP-SAT, which has no time limit (roadmap/compress.py), so each profile gets a wall-clock
# limit here: a worker past it is killed and the profile is recorded as a timeout.

_RECS: dict[str, dict[str, Any]] = {}
_STARTS: Any = None


def _init(starts: Any) -> None:
    global _STARTS
    _STARTS = starts
    _RECS.update({r["roll_no"]: r for r in records()})


def started(key: Any) -> None:
    """Mark when a limited task starts (its clock starts here, not when it was queued)."""
    _STARTS[key] = time.time()


def ways_task(key: tuple[str, str, str]) -> tuple[tuple[str, str, str], dict[str, Any]]:
    started(key)
    roll, goal, lv = key
    rec = _RECS[roll]
    base = {**rec, **settings_for(rec, goal)}
    evs = level_events(topic_order(build_plan(kb(), base, [], TODAY)), lv, random.Random(f"{roll}|{goal}|{lv}"))
    t = time.time()
    comp = build_plan(kb(), base, evs, TODAY, mode="compress")
    tc = time.time() - t
    problems = verify(kb(), base, evs, comp)
    t = time.time()
    ways = fit_options(kb(), base, evs, TODAY)
    return key, {"compress_status": comp["status"], "compress_problems": problems, "ways": ways,
                 "compress_seconds": round(tc, 2), "ways_seconds": round(time.time() - t, 2)}


def run_limited(task: Any, keys: list, workers: int, limit: float, label: str) -> dict:
    """Run task(key) -> (key, result) for every key in worker processes, each within `limit` seconds of starting
    (the task calls started(key) first). A task past the limit is recorded as {"timeout": True}: its pool is killed
    and the rest go on in a new one."""
    import multiprocessing as mp

    ctx = mp.get_context("spawn")
    starts = ctx.Manager().dict()
    results: dict = {}
    pending = list(keys)
    t0 = time.time()
    while pending:
        for k in pending:
            starts.pop(k, None)
        pool = ctx.Pool(workers, initializer=_init, initargs=(starts,))
        running = {k: pool.apply_async(task, (k,)) for k in pending}
        killed = False
        while running:
            for k in [k for k, a in running.items() if a.ready()]:
                try:
                    results[k] = running.pop(k).get()[1]
                except Exception as exc:  # noqa: BLE001
                    results[k] = {"error": f"{type(exc).__name__}: {exc}"}
                if len(results) % 500 == 0:
                    print(f"  {label} {len(results)}/{len(keys)}, {time.time() - t0:.0f}s", file=sys.stderr)
            now = time.time()
            late = [k for k in running if k in starts and now - starts[k] > limit]
            if late:
                for k in late:
                    results[k] = {"timeout": True}
                    running.pop(k)
                    print(f"  timeout after {limit:.0f}s: {k}", file=sys.stderr)
                pool.terminate()
                pool.join()
                killed = True
                break
            time.sleep(0.3)
        if not killed:
            pool.close()
            pool.join()
        pending = [k for k in pending if k not in results]
    return results


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    built = [r for r in rows if "error" not in r]
    valid = [r for r in built if not r["problems"]]
    short = [r for r in built if r["status"] != "fits"]
    done = [r for r in short if "compress_status" in r]
    groups: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for r in built:
        groups[(r["roll_no"], r["goal"])][r["level"]] = r
    full = [g for g in groups.values() if len(g) == 3]
    distinct = [g for g in full if g["beginner"]["goal_minutes"] > g["intermediate"]["goal_minutes"] > g["strong"]["goal_minutes"]
                and len({g[lv]["fingerprint"] for lv in LEVELS}) == 3]
    per_goal = {}
    for goal in sorted({r["goal"] for r in rows}):
        mine = [r for r in built if r["goal"] == goal]
        per_goal[goal] = {"plans": len(mine), "valid": sum(not r["problems"] for r in mine), "fits": sum(r["status"] == "fits" for r in mine)}
    per_level = {lv: {"plans": sum(r["level"] == lv for r in built), "valid": sum(r["level"] == lv and not r["problems"] for r in built),
                      "mean_goal_hours": round(sum(r["goal_minutes"] for r in built if r["level"] == lv) / 60 / max(1, sum(r["level"] == lv for r in built)), 1)}
                 for lv in LEVELS}
    problems = Counter(p.split(":")[0][:80] for r in built for p in r["problems"])
    return {
        "today": TODAY.isoformat(),
        "records": len({r["roll_no"] for r in rows}), "goals": len({r["goal"] for r in rows}), "profiles": len(rows),
        "errors": len(rows) - len(built), "error_kinds": Counter(r["error"].split(":")[0] for r in rows if "error" in r).most_common(5),
        "built": len(built), "valid": len(valid), "p1": round(len(valid) / max(1, len(built)), 4),
        "fits": len(built) - len(short), "does_not_fit": len(short),
        "timeouts": sum(bool(r.get("timeout")) for r in short),
        "compress_valid": sum(not r["compress_problems"] for r in done), "compress_fits": sum(r["compress_status"] == "fits" for r in done),
        "ways_offered": sum(bool(r["ways"]["more_minutes_per_day"] is not None or r["ways"]["later_date"]) for r in done),
        "compress_seconds_max": max((r["compress_seconds"] for r in done), default=0),
        "compress_seconds_p95": sorted(r["compress_seconds"] for r in done)[int(0.95 * (len(done) - 1))] if done else 0,
        "deterministic": sum(r["deterministic"] for r in built),
        "pairs": len(full), "distinct": len(distinct),
        "redundant_minutes": sum(r["redundant"] for r in built), "plans_with_redundant": sum(r["redundant"] > 0 for r in built),
        "per_level": per_level, "per_goal": per_goal, "top_problems": problems.most_common(10),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--students", type=int, default=0, help="only the first N records (0: all)")
    ap.add_argument("--goals", type=int, default=0, help="only the first N career goals (0: all)")
    ap.add_argument("--workers", type=int, default=4, help="about 450 MB each")
    ap.add_argument("--out", type=Path, help="write the summary and every row here, as JSON")
    ap.add_argument("--limit", type=float, default=60, help="seconds for one profile's ways out (CP-SAT has no limit of its own)")
    args = ap.parse_args()

    recs = records()[: args.students or None]
    goals = career_goals()[: args.goals or None]
    jobs = [(r, g) for r in recs for g in goals]
    t0 = time.time()
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(args.workers) as pool:
        futures = [pool.submit(one, job) for job in jobs]
        for i, fut in enumerate(as_completed(futures), start=1):
            rows += fut.result()
            if i % 200 == 0:
                print(f"  {i}/{len(jobs)} record-goal pairs, {time.time() - t0:.0f}s", file=sys.stderr)
    keys = [(r["roll_no"], r["goal"], r["level"]) for r in rows if "error" not in r and r["status"] != "fits"]
    print(f"  phase 1 done in {time.time() - t0:.0f}s; ways out for {len(keys)} roadmaps that do not fit", file=sys.stderr)
    found = run_limited(ways_task, keys, args.workers, args.limit, "ways out")
    for r in rows:
        r.update(found.get((r["roll_no"], r["goal"], r["level"]), {}))
    s = summarise(rows)
    s["seconds"] = round(time.time() - t0, 1)

    print(f"{s['profiles']} profiles: {s['records']} seeded records x {s['goals']} career goals x 3 levels, on {s['today']}")
    print(f"  built                {s['built']}   (refused with a named error: {s['errors']} {s['error_kinds']})")
    print(f"  P1 plan validity     {s['valid']}/{s['built']} = {100 * s['p1']:.2f}%   (target 100%)")
    print(f"  fit by the date      {s['fits']}; does not fit {s['does_not_fit']}: compress preview valid {s['compress_valid']}, fits {s['compress_fits']}; "
          f"more minutes or a later date offered {s['ways_offered']}; timed out after {args.limit:.0f}s: {s['timeouts']}")
    print(f"  keep-the-date solve  p95 {s['compress_seconds_p95']}s, max {s['compress_seconds_max']}s")
    print(f"  deterministic        {s['deterministic']}/{s['built']} (events reversed, same fingerprint)")
    print(f"  three levels differ  {s['distinct']}/{s['pairs']} record-goal pairs (beginner > intermediate > strong goal minutes, 3 roadmaps)")
    print(f"  redundant minutes    {s['redundant_minutes']} in {s['plans_with_redundant']} plans")
    for lv, v in s["per_level"].items():
        print(f"    {lv:13} {v['valid']}/{v['plans']} valid, mean {v['mean_goal_hours']} goal hours")
    if s["top_problems"]:
        print("  verifier problems:", *(f"    {n:5}  {p}" for p, n in s["top_problems"]), sep="\n")
    print(f"  {s['seconds']}s")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"summary": s, "rows": rows}, indent=1, default=str))
    ok = s["errors"] == 0 and s["timeouts"] == 0 and s["p1"] == 1 and s["deterministic"] == s["built"] and s["distinct"] == s["pairs"] and s["redundant_minutes"] == 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
