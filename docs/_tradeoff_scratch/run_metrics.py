"""Time-to-goal before vs after evidence, for Section 9. Same harness and seed as run_scenarios.py."""

from api.roadmap.build import build_plan
from harness import KB, TODAY, answers, plan, profile, summary, tracks

DSA = "sde_data_structures_and_algorithms"
p = profile("S1003")
base = plan(p)
found = sorted({m.split(".")[0] + "." + m.split(".")[1] for m in base["modules"]})[:8]
diag = [e for t in found for e in answers(t, "111", TODAY, source="diagnostic")]
t = f"{DSA}.sorting_and_searching"
strong = answers(t, "1111", TODAY) + [dict(answers(t, "1", TODAY, kind="written")[0], question_id="w", seq=9, at=TODAY.isoformat() + "T11:00:00")]
for label, ev in (("no evidence", []), ("skill check 3/3 on 8 topics", diag), ("sorting mastered", strong)):
    s = summary(plan(p, ev))
    print(f"{label:<30} goal {s['goal_h']:>6} h  modules {s['modules']:>4}  finish {s['finish']}  slack {s['slack_h']} h")
g = tracks.make_id(KB, "aiml", ["data_science"])
pn = profile("S1003", goal_id=g)
pb = "core_programming.python_basics"
ev = answers(pb, "1111", TODAY) + [dict(answers(pb, "1", TODAY, kind="written")[0], question_id="w2", seq=9, at=TODAY.isoformat() + "T11:00:00")]
for label, e in (("goal change, no evidence", []), ("goal change, python mastered", ev)):
    s = summary(plan(pn, e))
    print(f"{label:<30} goal {s['goal_h']:>6} h  modules {s['modules']:>4}  finish {s['finish']}")
a = build_plan(KB, p, [], TODAY)
b = build_plan(KB, p, [], TODAY, previous=a)
print("same-day rebuild with previous: same fingerprint", a["fingerprint"] == b["fingerprint"])
