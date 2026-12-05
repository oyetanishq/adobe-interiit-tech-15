#!/usr/bin/env python3
"""Skill-prerequisite graph pipeline.

  python run.py inspect  <file.sqlite|xlsx|csv>              show tables/columns so you can fill [source] in domain.toml
  python run.py new      <name>                              copy the template to domains/<name>
  python run.py titles   <domain_dir> [--units F]            list distinct resource/section titles (input for drafting skills)
  python run.py build    <domain_dir> [--units F] [--chunks F] [--out DIR] [--extra-chunks F --extra-sources A,B]
  python run.py ingest   <domain_dir> [--units F]            fetch the sheet's URLs -> work/<name>/content.db (needs internet)
  python run.py skills   <domain_dir>                        propose skills.csv from the unit titles (LLM or prompt pack)
  python run.py units    <domain_dir>                        propose unit->skill map (pattern + TF-IDF + LLM, closed vocabulary)
  python run.py edges    <domain_dir>                        propose prerequisite edges with verified quotes
  python run.py audit    <domain_dir> <out_dir>              mechanical invariants + provenance hashes
  python run.py all      <domain_dir> [--accept-proposed]    ingest -> propose (if missing) -> build -> audit -> viewer
  python run.py sample   <out_dir> [--n 40]                  draw the edge-labelling sample
  python run.py score    <out_dir> <labels1.csv> [labels2.csv]
"""
import argparse, shutil, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pandas as pd


def inspect(path):
    p = Path(path)
    if p.suffix.lower() in (".sqlite", ".sqlite3", ".db"):
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        for (t,) in con.execute("select name from sqlite_master where type='table' and name not like '%fts%' and name not like 'sqlite_%' order by 1"):
            n = con.execute(f'select count(*) from "{t}"').fetchone()[0]
            cols = [(r[1], r[2]) for r in con.execute(f'pragma table_info("{t}")')]
            print(f"\n== {t}  ({n} rows)")
            df = pd.read_sql(f'select * from "{t}" limit 60', con)
            for c, ty in cols:
                s = df[c].dropna().astype(str)
                avg = int(s.str.len().mean()) if len(s) else 0
                ex = (s.iloc[0][:60] + "...") if len(s) and len(s.iloc[0]) > 60 else (s.iloc[0] if len(s) else "")
                print(f"   {c:<28}{ty:<10} avg len {avg:<6} e.g. {ex!r}")
            long = [c for c, _ in cols if len(df) and df[c].dropna().astype(str).str.len().mean() > 300]
            if long:
                print(f"   -> long text in {long}: probably the content table for [source.chunks]")
            elif n:
                print("   -> short fields only: probably a catalogue/unit table for [source.units]")
    elif p.suffix.lower() in (".xlsx", ".xls"):
        for name, df in pd.read_excel(p, sheet_name=None).items():
            print(f"\n== sheet {name}  ({len(df)} rows)")
            for c in df.columns:
                s = df[c].dropna().astype(str)
                print(f"   {str(c):<28} e.g. {s.iloc[0][:60]!r}" if len(s) else f"   {c}")
    else:
        df = pd.read_csv(p)
        print(f"{len(df)} rows"); print(df.head(3).T.to_string())


def work_dir(domain):
    import gb
    cfg = gb.load_config(domain); w = HERE.parent / "work" / cfg["_dir"].name; w.mkdir(parents=True, exist_ok=True); return w


def content_db(domain, work):
    """content DB to use: the ingested one if it exists, else whatever [source.chunks] points to."""
    p = Path(work) / "content.db"
    return str(p) if p.exists() else None


def do_ingest(domain, units_path, work):
    import gb, gb_ingest
    cfg = gb.load_config(domain)
    if not cfg.get("ingest", {}).get("enabled", False): sys.exit("[ingest] enabled = true is not set in domain.toml")
    u = gb.read_table(cfg["source"]["units"], cfg["_dir"], gb.UNIT_COLS, units_path)
    out = Path(work) / "content.db"
    if out.exists(): out.unlink()
    (gb_ingest.run_folder if cfg['ingest'].get('folder') else gb_ingest.run)(u, cfg, str(out), work)
    return str(out)


def run_all(x, work):
    import gb, gb_ingest, gb_propose, gb_audit, shutil
    cfg = gb.load_config(x.domain); d = cfg["_dir"]
    if cfg.get("ingest", {}).get("enabled", False) and not x.skip_ingest and not (Path(work) / "content.db").exists():
        print("== 1. ingest"); do_ingest(x.domain, None, work)
    chunks = content_db(x.domain, work)
    sk = d / "skills.csv"
    if not sk.exists() or len(pd.read_csv(sk)) == 0:
        print("== 2. skills.csv is empty -> proposing skills"); rows = gb_propose.propose_skills(x.domain, work)
        if x.accept_proposed and rows: shutil.copy(Path(work) / "skills_proposed.csv", sk)
        else: sys.exit(f"STOP (human gate): review {work}/skills_proposed.csv, save it as {sk}, then re-run. (--accept-proposed skips the review - only for tests)")
    us = d / "unit_skill.csv"
    have = set(pd.read_csv(us).unit_id) if us.exists() and len(pd.read_csv(us)) else set()
    units = gb.read_table(cfg["source"]["units"], d, gb.UNIT_COLS)
    if len(have) < len(units):
        print(f"== 3. {len(units) - len(have)} units without an explicit skill mapping -> proposing")
        gb_propose.propose_units(x.domain, work, None, chunks)
        pp = Path(work) / "unit_skill_proposed.csv"
        if x.accept_proposed and pp.exists():
            P = pd.read_csv(pp).fillna(""); P = P[(P.skill_ids != "") & (~P.unit_id.isin(have))]
            old = pd.read_csv(us) if us.exists() and len(pd.read_csv(us)) else pd.DataFrame(columns=["unit_id", "skill_ids", "confidence"])
            pd.concat([old, P[["unit_id", "skill_ids", "confidence"]]]).to_csv(us, index=False)
    ep = d / "edges.csv"
    if not ep.exists() or len(pd.read_csv(ep)) == 0:
        print("== 4. edges.csv is empty -> proposing edges")
        rows = gb_propose.propose_edges(x.domain, work, None, chunks)
        if x.accept_proposed and rows:
            P = pd.DataFrame(rows); P = P[(P.strength != "") & (P.quote_grounded == 1)]
            P[["prereq_skill_id", "skill_id", "strength", "rationale"]].to_csv(ep, index=False)
    out = x.out or str(HERE.parent / "output" / d.name)
    print("== 5. build"); gb.build(x.domain, out, None, chunks, None, None)
    print("== 6. audit"); gb_audit.audit(x.domain, out, chunks or str(d / cfg["source"]["chunks"]["path"]), strict=False)
    print("\nopen:", Path(out) / "skill_graph_viewer.html", "\nnext: python pipeline/run.py sample", out, " (blinded labelling = the accuracy measurement)")


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("inspect"); a.add_argument("path")
    a = sub.add_parser("new"); a.add_argument("name")
    a = sub.add_parser("titles"); a.add_argument("domain"); a.add_argument("--units")
    a = sub.add_parser("build"); a.add_argument("domain"); a.add_argument("--units"); a.add_argument("--chunks"); a.add_argument("--out"); a.add_argument("--extra-chunks"); a.add_argument("--extra-sources", help="comma-separated source ids to take from --extra-chunks")
    for nm in ("ingest", "skills", "units", "edges"):
        a = sub.add_parser(nm); a.add_argument("domain"); a.add_argument("--units"); a.add_argument("--chunks")
    a = sub.add_parser("questions"); a.add_argument("domain"); a.add_argument("--units"); a.add_argument("--chunks"); a.add_argument("--blind", action="store_true", help="also ask a model each question WITHOUT the text"); a.add_argument("--accept-ready", action="store_true", help="write status=ready rows to domains/<name>/questions.csv"); a.add_argument("--skill", action="append", help="only this skill id (repeatable)")
    a = sub.add_parser("qsample"); a.add_argument("domain"); a.add_argument("--n", type=int, default=40)
    a = sub.add_parser("qscore"); a.add_argument("domain"); a.add_argument("labels", nargs="+")
    a = sub.add_parser("export"); a.add_argument("domain"); a.add_argument("--out"); a.add_argument("--map", help="csv: skill_id,roadmap_skill,roadmap_topic[,topic_label]"); a.add_argument("--source", help="questions csv (default domains/<name>/questions.csv)")
    a = sub.add_parser("audit"); a.add_argument("domain"); a.add_argument("out"); a.add_argument("--chunks")
    a = sub.add_parser("all"); a.add_argument("domain"); a.add_argument("--out"); a.add_argument("--accept-proposed", action="store_true"); a.add_argument("--skip-ingest", action="store_true")
    a = sub.add_parser("sample"); a.add_argument("out"); a.add_argument("--n", type=int, default=40)
    a = sub.add_parser("score"); a.add_argument("out"); a.add_argument("labels", nargs="+")
    x = ap.parse_args()
    if x.cmd == "inspect":
        inspect(x.path)
    elif x.cmd == "new":
        dst = HERE.parent / "domains" / x.name
        if dst.exists(): sys.exit(f"{dst} already exists")
        shutil.copytree(HERE.parent / "domains" / "_template", dst); print("created", dst, "\nnext: edit domain.toml, then run: python run.py titles", dst)
    elif x.cmd == "titles":
        import gb
        cfg = gb.load_config(x.domain)
        u = gb.read_table(cfg["source"]["units"], cfg["_dir"], gb.UNIT_COLS, x.units)
        t = u.groupby(["resource_name", "section"], dropna=False).size().reset_index(name="units")
        out = Path(x.domain) / "titles_for_skill_drafting.csv"; t.to_csv(out, index=False); print(len(t), "distinct titles ->", out)
    elif x.cmd == "build":
        import gb
        out = x.out or str(HERE.parent / "output" / Path(x.domain).name)
        gb.build(x.domain, out, x.units, x.chunks, x.extra_chunks, x.extra_sources.split(',') if x.extra_sources else None); print("outputs in", out)
    elif x.cmd in ("ingest", "skills", "units", "edges", "audit", "all"):
        import gb, gb_ingest, gb_propose, gb_audit
        work = work_dir(x.domain)
        if x.cmd == "ingest": do_ingest(x.domain, x.units, work)
        elif x.cmd == "skills": gb_propose.propose_skills(x.domain, work, x.units)
        elif x.cmd == "units": gb_propose.propose_units(x.domain, work, x.units, x.chunks or content_db(x.domain, work))
        elif x.cmd == "edges": gb_propose.propose_edges(x.domain, work, x.units, x.chunks or content_db(x.domain, work))
        elif x.cmd == "audit": gb_audit.audit(x.domain, x.out, x.chunks or content_db(x.domain, work), strict=False)
        else: run_all(x, work)
    elif x.cmd == "questions":
        import gb_questions as q
        q.questions(x.domain, work_dir(x.domain), x.units, x.chunks or content_db(x.domain, work_dir(x.domain)), x.blind, x.accept_ready, x.skill)
    elif x.cmd == "qsample":
        import gb_questions as q
        r, dc = q.qsample(x.domain, work_dir(x.domain), x.n); print(f"question_audit_sheet.csv written: {r} real questions + {dc} decoys in {work_dir(x.domain)}. Give each labeller a copy; fill the three 0/1 columns.")
    elif x.cmd == "qscore":
        import gb_questions as q
        q.qscore(work_dir(x.domain), x.labels)
    elif x.cmd == "export":
        import gb_questions as q
        q.export(x.domain, work_dir(x.domain), x.out or str(Path("output") / Path(x.domain).name / "question_pack"), x.map, x.source)
    elif x.cmd == "sample":
        import gb_validate as v
        r, d = v.sample(x.out, x.n); print(f"label_sheet.csv written: {r} real edges + {d} decoys. Give each labeller a copy.")
    elif x.cmd == "score":
        import gb_validate as v
        v.score(x.out, x.labels)


if __name__ == "__main__":
    main()
