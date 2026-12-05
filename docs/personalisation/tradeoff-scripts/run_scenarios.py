"""Runs the adaptation scenarios S1-S12 and the metrics against the pure roadmap engine on the real seed.
Read-only: nothing is written to the database or the seed. Output is pasted into Appendix A of the doc.

    cd docs/personalisation/tradeoff-scripts
    SEED=<repo>/data/seed <repo>/apps/api/.venv/bin/python run_scenarios.py > output.txt
"""

from __future__ import annotations

import copy
import json
from collections import Counter

from harness import KB, TODAY, PERSONAS, academic, answers, build_state, date, fit_options, module_diff, plan, profile, replan, summary, timedelta, tracks, verify
from api.roadmap.daycap import day_info
from api.roadmap.goals import check_goals
from api.roadmap.kb import KBError

DSA = "sde_data_structures_and_algorithms"


def h(title: str) -> None:
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100)


def show_changes(changes: list[dict], limit: int = 12) -> None:
    c = Counter(x["change"] for x in changes)
    print(f"  changes: {dict(c)}")
    changes = sorted(changes, key=lambda x: x["change"] == "moved")  # the moves (a rebuild from today) last
    for x in changes[:limit]:
        print(f"    {x['change']:<10} {x['module_id']:<80} | {x['reason']}")
    if len(changes) > limit:
        print(f"    ... {len(changes) - limit} more")


def topic_modules(pl: dict, topic: str) -> list[tuple[str, int, str]]:
    return [(mid, m["minutes"], m["kind"]) for mid, m in pl["modules"].items() if mid.startswith(topic + ".")]


# ------------------------------------------------------------------------------------------------ baseline + metrics
h("BASELINE: every seeded persona, today = 2026-08-03 (teaching week 3 of the 2026-odd term), no evidence yet")
base = {}
for roll in PERSONAS:
    p = profile(roll)
    pl = plan(p)
    base[roll] = (p, pl)
    print(roll, p["goal"]["variant_id"], json.dumps(summary(pl)))

h("METRICS over the 11 personas")
viol, fps_same, credit_ok, within_budget = 0, 0, 0, 0
for roll, (p, pl) in base.items():
    problems = verify(KB, p, [], pl)
    viol += len(problems)
    over_day = [x for x in problems if "over its" in x]
    within_budget += not over_day
    again = plan(profile(roll))
    fps_same += again["fingerprint"] == pl["fingerprint"]
    credit_ok += all(rc["status"] == "ok" for rc in pl["rule_checks"])
print(f"plans with no day over its minutes (verify): {within_budget}/11")
print(f"plans whose credits are within the limit (rule_checks all ok): {credit_ok}/11")
print(f"same inputs -> same fingerprint on a rebuild: {fps_same}/11")
print(f"total verifier problems: {viol}")
fits = sum(pl['status'] == 'fits' for _, pl in base.values())
print(f"full plans that fit before the target date with no evidence entered: {fits}/11")
classes = Counter(m["class"] for _, pl in base.values() for m in pl["modules"].values())
print(f"module classes across all 11 domain-goal roadmaps: {dict(classes)}")

# ------------------------------------------------------------------------------------------------ S1
h("S1 strong vs weak mid-semester quiz (S1003, sde:foundations+dsa) on sorting_and_searching")
p, pl0 = base["S1003"]
t = f"{DSA}.sorting_and_searching"
print("  before:", summary(pl0)["goal_h"], "h;", topic_modules(pl0, t))
for label, pat in (("strong: 4 MCQs right + a written answer passed", "1111"), ("weak: 3 MCQs wrong", "000")):
    ev = answers(t, pat, TODAY + timedelta(days=1))
    if pat == "1111":
        ev += [dict(answers(t, "1", TODAY + timedelta(days=1), kind="written")[0], question_id="sim-written", seq=9, at=(TODAY + timedelta(days=1)).isoformat() + "T11:00:00")]
    pl = plan(p, ev)
    st = build_state(KB, p, ev)
    print(f"  {label}: status of topic = {st.topics[t].status}; why = {st.why(t)}")
    print(f"     after: {summary(pl)['goal_h']} h; {topic_modules(pl, t)}")
    show_changes(module_diff(pl0, pl, ev, p), 8)

# ------------------------------------------------------------------------------------------------ S6
h("S6 fast learner: skill check 3/3 on each foundation topic, then mastery (4 right) (S1003)")
found = sorted({m.split('.')[0] + '.' + m.split('.')[1] for m in pl0["modules"]})
diag = []
for i, topic in enumerate(found[:8]):
    diag += answers(topic, "111", TODAY, source="diagnostic")
pl_d = plan(p, diag)
print("  topics checked:", found[:8])
print("  3/3 skill check (provisional):", summary(pl0)["goal_h"], "->", summary(pl_d)["goal_h"], "h; modules", len(pl0["modules"]), "->", len(pl_d["modules"]))
show_changes(module_diff(pl0, pl_d, diag, p), 6)
mast = []
for topic in found[:8]:
    mast += answers(topic, "1111", TODAY)
pl_m = plan(p, mast)
st = build_state(KB, p, mast)
print("  4/4 counted answers per topic:", summary(pl0)["goal_h"], "->", summary(pl_m)["goal_h"], "h; modules", len(pl0["modules"]), "->", len(pl_m["modules"]))
print("  statuses:", Counter(st.topics[x].status for x in found[:8]))
for x in found[:3]:
    print("   ", x, "->", st.why(x))

# ------------------------------------------------------------------------------------------------ S7
h("S7 struggling learner on graph_traversal (S1003): 3 wrong -> weak; 10 answers without mastery -> stuck; method event")
g = f"{DSA}.graph_traversal"
pre = [{"type": "finished", "module_id": m.module_id, "at": (TODAY + timedelta(days=1)).isoformat() + "T09:00:00"} for m in KB.chain[f"{DSA}.stacks_queues_lists"]]
pl_pre = plan(p, pre)
print("  prerequisite stacks_queues_lists finished first (2 modules)")
ev = pre + answers(g, "000", TODAY + timedelta(days=2))
pl = plan(p, ev)
st = build_state(KB, p, ev)
print("  3 wrong:", st.topics[g].status, "|", st.why(g), "| weak:", dict(st.weak))
show_changes(module_diff(pl_pre, pl, ev, p), 6)
ev10 = answers(g, "1010101010", TODAY + timedelta(days=2))
st = build_state(KB, p, ev10)
print("  10 alternating:", st.topics[g].status, "|", st.why(g))
ev_m = ev10 + [{"type": "method", "topic_id": g, "method": "worked_example", "at": (TODAY + timedelta(days=3)).isoformat() + "T09:00:00"}]
st = build_state(KB, p, ev_m)
print("  + method event:", st.topics[g].status, "|", st.why(g))

# ------------------------------------------------------------------------------------------------ S2
h("S2 hours cut mid-plan (S1003): 10 h/week -> 3 h/week")
ten = [80, 80, 80, 80, 80, 100, 100]
three = [20, 20, 20, 20, 20, 40, 40]
p10 = profile("S1003", minutes=ten)
pl10 = plan(p10)
print("  10 h/week:", summary(pl10))
p3 = profile("S1003", minutes=three)
pl3 = plan(p3)
print("  3 h/week full:", summary(pl3))
print("  3 h/week compress:", summary(plan(p3, mode="compress")))
print("  3 h/week fit options:", fit_options(KB, p3, [], TODAY))
d = day_info(KB, p3, date(2026, 8, 4))
print(f"  a teaching day at 3 h/week: available {d.base} min -> semester {d.semester}, goal {d.goal}")
# the lever that works on a domain goal: fewer tracks/topics
lite = tracks.make_id(KB, "sde", [])
print("  same 3 h/week, goal narrowed to", lite, ":", summary(plan(profile("S1003", goal_id=lite, minutes=three))))
# replan after two weeks at 3 h/week, using the 10 h roadmap as the accepted one
later = TODAY + timedelta(days=14)
r = replan(KB, p3, [], later, pl10)
print(f"  replan on {later}: missed {len(r['missed'])} items; shift offered={r['shift']['offered']} ({r['shift']['why_not']}); compress offered={r['compress']['offered']} ({r['compress']['why_not']}); other options={r['other_options']}")

# ------------------------------------------------------------------------------------------------ S3
h("S3 exam weeks: midsem 2026-09-02..08 (S1003), exam pause off vs on (before 7, rest 2, ramp 5)")
on = profile("S1003", exam_pause={"on": True, "before": 7, "rest": 2, "ramp": 5})
off = profile("S1003")
print(f"  {'date':<11}{'off: kind':<14}{'sem':>5}{'goal':>6}   {'on: kind':<14}{'sem':>5}{'goal':>6}")
for k in range(-9, 16):
    dd = date(2026, 9, 2) + timedelta(days=k)
    a, b = day_info(KB, off, dd), day_info(KB, on, dd)
    print(f"  {dd.isoformat():<11}{a.kind:<14}{a.semester:>5}{a.goal:>6}   {b.kind:<14}{b.semester:>5}{b.goal:>6}")
print("  plan off:", summary(plan(off)))
print("  plan on: ", summary(plan(on)))

# ------------------------------------------------------------------------------------------------ S4 / S10 credits
h("S4/S10 credit limit (S1002, honours): the engine's credit check; limit lowered in memory to show the 'over' path")
p2, pl2 = base["S1002"]
print("  real limit:", [(r["term_id"], r["credits"], r["max"], r["status"]) for r in pl2["rule_checks"]])
kb_rules = copy.deepcopy(KB.rules)
KB.rules["programmes"]["btech_chemical"]["credits_per_semester"][0]["max"] = 60
pl_over = plan(p2)
print("  limit 60 (in memory only):", [(r["term_id"], r["credits"], r["max"], r["status"]) for r in pl_over["rule_checks"]])
print("  verifier says:", [x for x in verify(KB, p2, [], pl_over) if "credit" in x])
KB.rules = kb_rules

# ------------------------------------------------------------------------------------------------ S10 impossible
h("S10 impossible requests")
tight = profile("S1003", hard=TODAY + timedelta(days=42))
pt = plan(tight)
print("  target in 6 weeks, full:", summary(pt))
print("  compress:", summary(plan(tight, mode="compress")))
print("  what would make it fit:", fit_options(KB, tight, [], TODAY))
bad = profile("S1005", goals=[{"variant_id": tracks.make_id(KB, "aiml", ["data_science"]), "hard_date": "2027-03-01", "rank": 1, "share": 0.9}])
try:
    check_goals(KB, bad)
except KBError as e:
    print("  second goal with share 0.9 ->", e.code, ":", e)
many = profile("S1005", goals=[{"variant_id": (tracks.make_id(KB, "aiml", ["nlp"]) if dm == "aiml+nlp" else tracks.make_id(KB, dm, [])), "hard_date": "2027-03-01", "rank": i + 1, "share": 0.1} for i, dm in enumerate(["aiml", "cbf", "chemical", "aiml+nlp"])])
try:
    check_goals(KB, many)
except KBError as e:
    print("  four other goals ->", e.code, ":", e)

# ------------------------------------------------------------------------------------------------ multi-goal
h("Multi-goal (S1005): primary sde:foundations+dsa+backend, second goal aiml:foundations+data_science at share 0.3")
mg = profile("S1005", goals=[{"variant_id": tracks.make_id(KB, "aiml", ["data_science"]), "hard_date": "2027-04-30", "rank": 1, "share": 0.3}])
pm = plan(mg)
print("  ", summary(pm))
for gl in pm["goals"]:
    print("   goal", gl["variant_id"], "share", gl["share"], gl["status"], "goal h", round(gl["goal_minutes"] / 60, 1), "cap h", round(gl["goal_capacity_minutes"] / 60, 1), "finish", gl["finish_date"])
shared = [mid for mid, m in pm["modules"].items() if len(m.get("goals", [])) > 1]
print(f"   modules planned once for both goals: {len(shared)} ({sum(pm['modules'][x]['minutes'] for x in shared) / 60:.1f} h)")

# ------------------------------------------------------------------------------------------------ S8
h("S8 student overrides (S1003): drop a topic from the goal; claim a module")
drop_topic = f"{DSA}.competitive_programming_practice"
gid = tracks.make_id(KB, "sde", ["dsa"], drop=[drop_topic])
pd = plan(profile("S1003", goal_id=gid))
print("  drop", drop_topic, ":", summary(pl0)["goal_h"], "->", summary(pd)["goal_h"], "h", "| goal id", gid)
show_changes(module_diff(pl0, pd, [], profile("S1003", goal_id=gid)), 4)
keep = f"{DSA}.algorithm_efficiency"
print("  topics the dsa targets still need if algorithm_efficiency were dropped:", tracks.needed_by(KB, tracks.make_id(KB, "sde", ["dsa"]), keep))
first = next(mid for mid in pl0["modules"] if mid.startswith(f"{DSA}.hashing_dictionaries."))
cl = [{"type": "claim", "module_id": first, "at": TODAY.isoformat() + "T09:00:00"}]
pc = plan(p, cl)
show_changes(module_diff(pl0, pc, cl, p), 3)

# ------------------------------------------------------------------------------------------------ S9
h("S9 goal change sde:foundations+dsa -> aiml:foundations+data_science (S1003), with and without the S6 evidence")
new_goal = tracks.make_id(KB, "aiml", ["data_science"])
pn = profile("S1003", goal_id=new_goal)
shared_t = "core_programming.python_basics"
mast = mast + answers(shared_t, "1111", TODAY) + [dict(answers(shared_t, "1", TODAY, kind="written")[0], question_id="sim-w-pb", seq=20, at=TODAY.isoformat() + "T11:30:00")]
print("  evidence: S6 answers plus python_basics mastered (4 MCQs + a written answer); status:", build_state(KB, pn, mast).topics[shared_t].status)
pl_m = plan(p, mast)
a = plan(pn)
b = plan(pn, mast)
print("  new goal, no evidence:", summary(a))
print("  new goal, S6 evidence carried:", summary(b))
st = build_state(KB, pn, mast)
reused = sorted(t for t, ts in st.topics.items() if ts.status == "mastered" and t in KB.variants[new_goal].topic_levels)
print("  mastered topics the new goal also plans (reused, not re-taught):", reused, "| its modules (ids under sde_programming.*) in the new plan:", sum(m.module_id in b["modules"] for m in KB.chain[shared_t]), "with evidence vs", sum(m.module_id in a["modules"] for m in KB.chain[shared_t]), "without")
print("  related topics started ahead:", {k: v.status for k, v in st.topics.items() if v.status == "provisional"})
print("  old->new change list:")
show_changes(module_diff(pl_m, b, mast, pn), 6)

# ------------------------------------------------------------------------------------------------ S5 / S11 grades
h("S5/S11 grades and backlogs (S1005: F in CH4-05 on the 2nd attempt)")
a5 = academic("S1005")
print("  grades on record:", {k: v for k, v in a5["grades"].items() if v in ("F", "D", "C-")})
print("  course->topic links in this seed:", len(KB.course_topics), "| grade-driven topic evidence for S1005:", build_state(KB, profile("S1005"), []).summary()["evidence"] or "none")

h("done")
