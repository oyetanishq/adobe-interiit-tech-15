"""SQL story cases (docs/assessment/sql-game/sql-story-questions.md): check them, build their task folders, try a query.

Run from this folder with the API's environment (the build imports `api.stories`; the checks use apps/grader
and apps/executor):

    uv run --project ../../apps/api python stories.py check [CASE ...] [--chapter N ...]
    uv run --project ../../apps/api python stories.py build [CASE ...]      # validate, then write out/<id>/
    uv run --project ../../apps/api python stories.py sql CASE VARIANT "SELECT ..."   # run a query on a case's data
    uv run --project ../../apps/api python stories.py dump CASE VARIANT DIR             # write a variant's CSVs
    uv run --project ../../apps/api python stories.py grade DIR     # grade DIR/<question id>.sql on both variants

Then, from apps/api, append the folders: `uv run python scripts/append_practicals.py
../../questions-generator/part-b/out/sql-core-*`, and the written items: `uv run python scripts/append_written.py
../../questions-generator/part-b/cases/*/written.json`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import build as b  # noqa: E402
from lib import validate as v  # noqa: E402


def cases(names: list[str]) -> list[str]:
    return names or sorted(p.name for p in b.CASES.iterdir() if (p / "case.yaml").is_file())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "build", "show", "sql", "dump", "grade", "e2e"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--chapter", type=int, action="append")
    a = ap.parse_args()
    if a.cmd == "check":
        ok = True
        for case in cases(a.args):
            print(f"== {case}")
            ok &= b.check(case, set(a.chapter or []))[2]
        raise SystemExit(0 if ok else 1)
    if a.cmd == "build":
        for case in cases(a.args):
            print(f"== {case}")
            for folder in b.build(case):
                print(f"   wrote {folder.relative_to(b.HERE)}")
        return
    if a.cmd == "show":  # a chapter's reference result on both variants, to check its clue against the data
        c = b.load_case(a.args[0])
        ch = next(x for x in c["chapters"] if x["chapter"] == int(a.args[1]))
        for variant in b.VARIANTS:
            r = v.run(v.connect({t: c["worlds"][variant][t] for t in ch["tables"]}), ch["reference"])
            print(f"-- {variant}\n{r.error or v._show(r, 40)}")
        return
    if a.cmd == "e2e":  # the built folders through the grader's loader, the executor's kernel and sql_facts
        from lib import e2e

        bad = 0
        for case in cases(a.args):
            for ch in b.load_case(case)["chapters"]:
                folder = b.OUT / ch["id"]
                ref = e2e.grade(folder, ch["reference"])
                ok_ref = e2e.full_marks(ref)
                trap_marks = [e2e.grade(folder, t["sql"]) for t in ch.get("traps") or []]
                caught = [f["sql.rows"]["passed"] != f["sql.rows"]["total"] for f in trap_marks]
                alts = [e2e.full_marks(e2e.grade(folder, x["sql"])) for x in ch.get("alternates") or []]
                # the case room names a trap by its sample result: the executor's must match the fingerprint built offline.
                # A trap of more than TRAP_ROWS rows has no digest and is never named (the executor also caps its rows)
                stored = {t["why"]: t for t in yaml.safe_load((folder / "question.yaml").read_text())["story"].get("traps") or []}

                def same_print(t: dict, folder: Path = folder, stored: dict = stored) -> bool:
                    got, want = e2e.sample_print(folder, t["sql"]), stored.get(t["why"].strip(), {})
                    return got["digest"] == want.get("digest") and (want.get("digest") is None or got["rows"] == want.get("rows"))

                prints = [same_print(t) for t in ch.get("traps") or []]
                good = ok_ref and all(caught) and all(alts) and all(prints)
                bad += not good
                print(f"{'ok ' if good else 'FAIL'} {ch['id']:<32} reference {'full marks' if ok_ref else ref['sql.rows.detail']}"
                      f" · traps caught {sum(caught)}/{len(caught)} · alternates full {sum(alts)}/{len(alts)}"
                      f" · trap prints {sum(prints)}/{len(prints)}")
        raise SystemExit(1 if bad else 0)
    if a.cmd == "grade":  # someone else's queries (a blind solve) against the references, as the grader compares
        folder, bad = Path(a.args[0]), 0
        for case in cases([]):
            c = b.load_case(case)
            for ch in c["chapters"]:
                f = folder / f"{ch['id']}.sql"
                if not f.is_file():
                    continue
                verdicts = []
                for variant in b.VARIANTS:
                    con = v.connect({t: c["worlds"][variant][t] for t in ch["tables"]})
                    want, got = v.run(con, ch["reference"]), v.run(con, f.read_text())
                    cmp = None if got.error else v.same(want, got, v.grading_opts(ch))
                    ok = cmp is not None and cmp.columns_match and cmp.rows_match
                    verdicts.append(f"{variant} {'ok' if ok else 'DIFFERS'}")
                    if not ok:
                        bad += 1
                        print(f"   {ch['id']} {variant}: {got.error or ''}\n   want\n{v._show(want, 12)}\n   got\n{v._show(got, 12)}")
                print(f"{ch['id']:<32} " + " · ".join(verdicts))
        raise SystemExit(1 if bad else 0)
    case, variant = a.args[0], a.args[1]
    world = b.load_case(case)["worlds"][variant]
    if a.cmd == "dump":
        out = Path(a.args[2])
        out.mkdir(parents=True, exist_ok=True)
        for name, t in world.items():
            (out / f"{name}.csv").write_text(t.csv(), encoding="utf-8")
        print(f"wrote {len(world)} tables to {out}")
        return
    r = v.run(v.connect(world), a.args[2])
    print(r.error or v._show(r, 40))


if __name__ == "__main__":
    main()
