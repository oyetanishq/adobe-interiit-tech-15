"""R1: the same proposal accepted many times at the same moment (docs/stress-testing/README.md).

Pass: exactly one new plan version per round, exactly one request answered `accepted`, every other one a 409 (the
proposal is no longer pending), never a 500; the proposal ends `accepted`.

    uv run --with httpx --with "psycopg[binary]" races/r1_double_accept.py --out results/x/r1.json
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

import httpx

from common import BASE, USERS, at_once, db, login, plan_versions, propose_hours, write_result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, default=50)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--out")
    args = ap.parse_args()

    user = USERS[-1]  # the last student, so a load test running on the first ones does not interfere
    cookies = login(user["email"])
    conn = db()
    rounds, ok = [], True
    for r in range(args.rounds):
        proposal = propose_hours(cookies)
        before = plan_versions(conn, user["id"])

        def accept(_: int) -> tuple[int, str]:
            res = httpx.post(f"{BASE}/api/me/proposals/{proposal['id']}", json={"accept": True}, cookies=cookies, timeout=60)
            status = res.json().get("status") if res.status_code == 200 else None
            return res.status_code, status or res.text[:120]

        results, wall = at_once(args.threads, accept)
        after = plan_versions(conn, user["id"])
        final = conn.execute("SELECT status FROM proposals WHERE id = %s", (proposal["id"],)).fetchone()[0]
        codes = Counter(x[0] if isinstance(x, tuple) else type(x).__name__ for x in results)
        accepted = sum(1 for x in results if isinstance(x, tuple) and x == (200, "accepted"))
        new_versions = len(after) - len(before)
        passed = new_versions == 1 and accepted == 1 and codes.get(500, 0) == 0 and final == "accepted" and set(codes) <= {200, 409}
        ok &= passed
        rounds.append({"round": r + 1, "proposal": proposal["id"], "requests": args.threads, "status_codes": dict(codes),
                       "answered_accepted": accepted, "new_plan_versions": new_versions, "proposal_status": final,
                       "wall_s": round(wall, 3), "pass": passed})
    write_result(args.out, {"test": "R1 same proposal accepted at once", "student": user["id"], "rounds": rounds, "pass": ok})
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
