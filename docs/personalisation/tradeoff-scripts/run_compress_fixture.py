"""The MUST/SHOULD/COULD compress path, run on the test catalogue (apps/api/tests/fixtures/old-catalogue), the only
catalogue with skills below necessity 75. The shipped domain goals are all MUST (tracks.py:126), so this path never
cuts anything for them. Read-only. Run from apps/api, with the tests' environment:

    cd apps/api && ../../apps/api/.venv/bin/python ../../docs/personalisation/tradeoff-scripts/run_compress_fixture.py
"""

import os
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

API = Path.cwd()
sys.path.insert(0, str(API))
sys.path.insert(0, str(API / "src"))
os.environ["CATALOGUE_DIR"] = os.environ["ENGINE_SEED_DIR"] = str(API / "tests" / "fixtures" / "old-catalogue")
os.environ["QUESTIONS_DIR"] = str(API / "tests" / "fixtures" / "old-questions")
os.environ["QUESTIONS_SOURCE"] = "seed"
os.environ["SEED_DIR"] = str(API.parents[1] / "data" / "seed")

from api.engine import kb  # noqa: E402
from api.roadmap.build import build_plan  # noqa: E402
from api.roadmap.replan import fit_options, replan  # noqa: E402
from api.roadmap.verify import verify  # noqa: E402
from tests.test_evidence import TODAY, profile  # noqa: E402

p = profile()
print("goal", p["goal"], "today", TODAY)
full = build_plan(kb(), p, [], TODAY)
print("full:", full["status"], "goal h", full["summary"]["goal_minutes"] / 60, "classes", dict(Counter(m["class"] for m in full["modules"].values())))
for hard in ("2025-11-01", "2025-10-20"):
    p["goal"]["hard_date"] = hard
    f = build_plan(kb(), p, [], TODAY)
    c = build_plan(kb(), p, [], TODAY, mode="compress")
    print(f"\nhard date {hard}: full {f['status']} short {f['summary']['shortfall_minutes'] / 60:.1f} h; fit options {fit_options(kb(), p, [], TODAY)}")
    print(f"  compress: {c['status']}, goal h {c['summary']['goal_minutes'] / 60:.1f}, finish {c['summary']['finish_date']}, cuts {dict(Counter((x['action'], x['class']) for x in c['cuts']))}, MUST kept {sum(1 for m in c['modules'].values() if m['class'] == 'MUST')}")
    for x in c["cuts"][:5]:
        print(f"    {x['action']:<9} {x['class']:<6} w={x['weight']:.2f} {x['minutes_before']}->{x['minutes_after']} min  {x['title']}")
    print("  verify:", verify(kb(), p, [], c))
# missed work: follow 10 days, then 3 idle days
p["goal"]["hard_date"] = "2026-03-31"
v1 = build_plan(kb(), p, [], TODAY)
done = []
for day in v1["days"][:10]:
    for e in day["entries"]:
        if e["kind"] == "goal":
            done.append({"type": "finished", "module_id": e["module_id"], "at": day["date"] + "T20:00:00"})
r = replan(kb(), p, done, TODAY + timedelta(days=13), v1)
print(f"\nmissed work after 10 days followed + 3 idle: missed {len(r['missed'])}; shift offered {r['shift']['offered']} finish {r['shift']['finish_date']} disruption {r['shift']['plan']['disruption']}; compress offered {r['compress']['offered']} keeps finish {r['compress']['keeps_previous_finish_date']} shortened {r['compress']['shortened']} dropped {r['compress']['dropped']} disruption {r['compress']['plan']['disruption']}")
for ch in [c for c in r["compress"]["plan"]["changes"] if c["change"] != "moved"][:4]:
    print("   ", ch["change"], ch["title"], "|", ch["reason"])
