"""PROOF tooling. Two different things, kept apart on purpose:

  audit(...)   MECHANICAL checks that must hold for any build (run automatically at the end of `all`). Failing one = bug or bad input.
               They prove the graph is internally consistent and every quote is real. They do NOT prove the edges are right.
  validate     (gb_validate.py) blinded human labelling of a sample against baselines: the only thing that measures accuracy.

Writes audit_report.md + provenance.json (sha256 of every input/config file and of the outputs) so a result can be reproduced and
tampering/drift is visible.
"""
import hashlib, json, re, sqlite3
from pathlib import Path
import pandas as pd


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()[:16]


def _norm(t):
    return re.sub(r"\s+", " ", str(t)).strip()


def audit(domain_dir, out_dir, chunks_db=None, strict=True):
    d, o = Path(domain_dir), Path(out_dir)
    S = pd.read_csv(o / "skills.csv"); E = pd.read_csv(o / "skill_prerequisites.csv").fillna("")
    R = pd.read_csv(o / "resource_skill_map.csv")
    res = []                                    # (name, ok, detail)

    def chk(name, ok, detail=""): res.append((name, bool(ok), detail))
    ids = set(S.skill_id)
    chk("every edge endpoint is a declared skill", E.prereq_skill_id.isin(ids).all() and E.skill_id.isin(ids).all())
    chk("no self-loops, no duplicate edges", (E.prereq_skill_id != E.skill_id).all() and not E.duplicated(["prereq_skill_id", "skill_id"]).any())
    adj = {}
    for a, b in zip(E.prereq_skill_id, E.skill_id): adj.setdefault(a, []).append(b)
    state, cyc = {}, []

    def dfs(u):
        state[u] = 1
        for v in adj.get(u, []):
            if state.get(v) == 1: cyc.append((u, v)); return
            if v not in state: dfs(v)
        state[u] = 2
    for u in list(adj):
        if u not in state: dfs(u)
    chk("graph is acyclic (a valid learning order exists)", not cyc, str(cyc[:3]))

    hadj = {}
    for a, b, st_ in zip(E.prereq_skill_id, E.skill_id, E.strength):
        if st_ == "hard": hadj.setdefault(a, []).append(b)

    def reach(a, b, skip, g=None):
        g = adj if g is None else g
        seen, st = set(), [a]
        while st:
            x = st.pop()
            for y in g.get(x, []):
                if (x, y) == skip or y in seen: continue
                if y == b: return True
                seen.add(y); st.append(y)
        return False
    # rule: a hard edge is redundant only if a path of hard edges implies it; a soft edge if any path does
    red = [(a, b) for a, b, st_ in zip(E.prereq_skill_id, E.skill_id, E.strength) if reach(a, b, (a, b), hadj) or (st_ == "soft" and reach(a, b, (a, b)))]
    chk("transitively reduced (hard edge: no hard path implies it; soft edge: no path implies it)", not red, f"{len(red)} redundant: {red[:3]}")
    chk("every unit maps to at least one valid skill", R.skill_id.isin(ids).all() and R.unit_id.nunique() > 0)
    chk("every skill is taught by at least one unit", set(R.skill_id) >= ids, f"no units: {sorted(ids - set(R.skill_id))[:8]}")

    # quote grounding: the stored quote must literally occur in the cited chunk of the content DB
    q = E[E.source_quote != ""]
    bad, tot = [], len(q)
    if tot and chunks_db and Path(chunks_db).exists():
        con = sqlite3.connect(f"file:{chunks_db}?mode=ro", uri=True)
        for r in q.itertuples():
            cid = str(r.source_chunk_ids).split("|")[0]
            row = con.execute("select text from content_chunks where chunk_id=?", (cid,)).fetchone()
            if not row or _norm(r.source_quote).lower() not in _norm(row[0]).lower(): bad.append((r.prereq_skill_id, r.skill_id, cid))
        con.close()
        chk(f"all {tot} quoted evidence strings exist verbatim in the cited chunk", not bad, f"{len(bad)} not found: {bad[:3]}")
    else:
        chk("quote grounding", tot == 0, "content DB not available - quotes could not be re-checked" if tot else "")
    # evidence accounting (informational, never a pass/fail claim about correctness)
    judge = len(E[(E.order_support == 0) & (E.source_quote == "")])
    info = dict(edges=len(E), hard=int((E.strength == "hard").sum()), with_order_votes=int((E.order_support > 0).sum()),
                with_verified_quote=int((E.source_quote != "").sum()), judgement_only=judge,
                votes_against_direction=int((E.order_conflict > E.order_support).sum()), needs_review=int(E.get("needs_review", pd.Series(dtype=int)).sum()))
    ok = all(x[1] for x in res)
    L = ["# Audit report", "", f"Result: **{'PASS' if ok else 'FAIL'}**  (mechanical consistency only - see 'What this does not show')", "",
         "| check | result | detail |", "|---|---|---|"] + [f"| {n} | {'pass' if k else '**FAIL**'} | {dt} |" for n, k, dt in res]
    L += ["", "## Evidence accounting", ""] + [f"- {k}: {v}" for k, v in info.items()]
    L += ["", "## What this does not show", "",
          "- That any edge is *correct*. Order votes and text cues are signals that agree or disagree; agreement is not accuracy.",
          "- Accuracy is measured only by the blinded labelling study (`run.py sample` / `score`) against the baseline arms.",
          f"- {judge} edge(s) rest on curator judgement alone (no course order vote, no quote). They are the ones to review first."]
    (o / "audit_report.md").write_text("\n".join(L), encoding="utf8")
    files = {"domain.toml": d / "domain.toml", "skills.csv(in)": d / "skills.csv", "edges.csv(in)": d / "edges.csv", "unit_skill.csv(in)": d / "unit_skill.csv",
             "adjudications.csv(in)": d / "adjudications.csv", "skills.csv(out)": o / "skills.csv", "skill_prerequisites.csv(out)": o / "skill_prerequisites.csv",
             "resource_skill_map.csv(out)": o / "resource_skill_map.csv"}
    if chunks_db and Path(chunks_db).exists(): files["content_db"] = Path(chunks_db)
    (o / "provenance.json").write_text(json.dumps({k: sha(v) for k, v in files.items() if Path(v).exists()}, indent=1))
    print("audit:", "PASS" if ok else "FAIL", f"({sum(k for _, k, _ in res)}/{len(res)} checks) -> {o/'audit_report.md'}")
    for n, k, dt in res:
        if not k: print("  FAIL:", n, dt)
    if strict and not ok: raise SystemExit("audit failed")
    return ok, res, info
