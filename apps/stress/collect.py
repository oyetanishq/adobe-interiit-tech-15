"""Summarise one run folder's k6 summaries and race results as a table (docs/stress-testing/README.md).

    python3 collect.py results/<run>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def ms(v: float | None) -> str:
    return "-" if v is None else (f"{v:.0f} ms" if v < 1000 else f"{v / 1000:.2f} s")


def main(folder: str) -> None:
    run = Path(folder)
    rows = []
    for f in sorted(run.glob("*.json"), key=lambda p: (re.sub(r"-\d+$", "", p.stem), int((re.findall(r"-(\d+)$", p.stem) or ["0"])[0]))):
        d = json.loads(f.read_text())
        if "metrics" not in d:
            rows.append((f.stem, "", "", "", "", "", "PASS" if d.get("pass") else "FAIL"))
            continue
        m = d["metrics"]
        dur = m.get("chat_turn_ms") or m.get("change_flow_ms") or m.get("http_req_duration", {})
        reqs = m.get("http_reqs", {})
        failed = m.get("http_req_failed", {}).get("value")
        vus = m.get("vus_max", {}).get("max") or m.get("vus_max", {}).get("value")
        rows.append((f.stem, str(int(vus or 0)), f"{reqs.get('rate', 0):.1f}", ms(dur.get("med")), ms(dur.get("p(95)")), ms(dur.get("p(99)")),
                     "-" if failed is None else f"{failed * 100:.2f}%"))
    head = ("test", "users", "req/s", "median", "p95", "p99", "errors / result")
    widths = [max(len(str(r[i])) for r in [head, *rows]) for i in range(len(head))]
    for r in [head, tuple("-" * w for w in widths), *rows]:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, widths)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else sorted(Path("results").glob("*/"))[-1].as_posix())
