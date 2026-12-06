"""R2: two different proposals built on the same plan version, accepted at the same moment
(docs/stress-testing/README.md).

Pass, every round: exactly one is accepted and one new plan version is saved; the other is refused as stale (409)
and ends `stale`; never both, never a 500.

    uv run --with httpx --with "psycopg[binary]" races/r2_two_proposals.py --out results/x/r2.json
"""

from __future__ import annotations

import argparse
import sys

import httpx

from common import BASE, USERS, at_once, db, login, plan_versions, propose_hours, write_result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--out")
    args = ap.parse_args()

    user = USERS[-2]
    cookies = login(user["email"])
    conn = db()
    rounds, ok = [], True
    for r in range(args.rounds):
        a = propose_hours(cookies, (3, 1, 2, 4))
        b = propose_hours(cookies, (4, 2, 1, 3))
        if a["base_plan_version"] != b["base_plan_version"] or a["id"] == b["id"]:
            raise RuntimeError("the two proposals are not built on the same plan version")
        before = plan_versions(conn, user["id"])
        ids = [a["id"], b["id"]]

        def accept(i: int) -> tuple[int, str]:
            res = httpx.post(f"{BASE}/api/me/proposals/{ids[i]}", json={"accept": True}, cookies=cookies, timeout=60)
            return res.status_code, (res.json().get("status") if res.status_code == 200 else res.text[:120])

        results, wall = at_once(2, accept)
        after = plan_versions(conn, user["id"])
        finals = [conn.execute("SELECT status FROM proposals WHERE id = %s", (i,)).fetchone()[0] for i in ids]
        codes = sorted(x[0] if isinstance(x, tuple) else 0 for x in results)
        passed = codes == [200, 409] and len(after) - len(before) == 1 and sorted(finals) == ["accepted", "stale"]
        ok &= passed
        rounds.append({"round": r + 1, "proposals": ids, "base_version": a["base_plan_version"], "status_codes": codes,
                       "final_status": finals, "new_plan_versions": len(after) - len(before), "wall_s": round(wall, 3), "pass": passed})
    write_result(args.out, {"test": "R2 two proposals on one version accepted at once", "student": user["id"], "rounds": rounds, "pass": ok})
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
