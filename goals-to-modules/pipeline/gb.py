"""Generic skill-prerequisite graph builder.

Everything specific to a subject (AI/ML, SDE, product ...) lives in a domain folder:
  domain.toml, skills.csv, edges.csv (optional), unit_skill.csv (optional), goals.csv, goal_skills.csv,
  adjudications.csv (optional).
This module reads those plus the content database and runs the same stages for every domain.
"""
import collections, itertools, json, os, re, shutil, sqlite3, tomllib
from pathlib import Path

import pandas as pd

UNIT_COLS = ["unit_id", "resource_name", "resource_type", "section", "minutes", "difficulty", "role", "skill_area", "resource_id", "seq", "unit_title", "url", "url_status", "extra_urls"]
CHUNK_COLS = ["chunk_id", "source_id", "page_url", "page_title", "heading", "text", "words", "licence"]

# ------------------------------------------------------------------ config and tables
def load_config(domain_dir):
    d = Path(domain_dir)
    cfg = tomllib.loads((d / "domain.toml").read_text(encoding="utf-8"))
    cfg["_dir"] = d
    return cfg


def read_table(spec, base, wanted, path_override=None):
    """Read a units/chunks table from xlsx, csv or sqlite and rename its columns to canonical names."""
    if not spec:
        return pd.DataFrame(columns=wanted)
    path = Path(path_override) if path_override else (Path(base) / spec["path"])
    kind = spec.get("kind") or path.suffix.lstrip(".").lower().replace("sqlite3", "sqlite").replace("db", "sqlite")
    if kind in ("xlsx", "xls"):
        df = pd.read_excel(path, sheet_name=spec.get("sheet", 0))
    elif kind == "csv":
        df = pd.read_csv(path)
    elif kind == "sqlite":
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        q = spec.get("query") or f"select * from {spec['table']}"
        df = pd.read_sql(q, con)
        con.close()
    else:
        raise SystemExit(f"unknown source kind {kind!r}")
    cols = spec.get("columns", {})
    missing = [src for src in cols.values() if src not in df.columns]
    if missing:
        raise SystemExit(f"{path.name}: columns {missing} not found. Available: {list(df.columns)}")
    df = df.rename(columns={src: canon for canon, src in cols.items()})
    for c in wanted:
        if c not in df.columns:
            df[c] = None
    return df


def read_optional_csv(path, cols):
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return pd.DataFrame(columns=cols)
    df = pd.read_csv(p, dtype=str).fillna("")
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    return df


# ------------------------------------------------------------------ stage 1: skills and unit -> skill map
def load_skills(d):
    s = pd.read_csv(d / "skills.csv", dtype=str).fillna("")
    for c in ("title_patterns", "generic", "patterns", "level", "description", "domain"):
        if c not in s.columns:
            s[c] = ""
    if len(s) == 0:
        raise SystemExit("skills.csv is empty. Draft the skill list first (see README, step 2 of 'Starting a new domain').")
    dup = s[s.skill_id.duplicated()].skill_id.tolist()
    if dup:
        raise SystemExit(f"duplicate skill ids: {dup}")
    SK = {}
    for r in s.itertuples():
        pat = r.patterns.strip()
        SK[r.skill_id] = dict(id=r.skill_id, label=r.label, domain=r.domain, level=int(r.level or 1), desc=r.description,
                              rx=re.compile(pat, re.I) if pat else None,
                              trx=re.compile(r.title_patterns, re.I) if r.title_patterns.strip() else None,
                              generic=str(r.generic).strip() in ("1", "true", "True"))
    return SK


def title_hit(v, title):
    return bool((v["rx"] and v["rx"].search(title)) or (v["trx"] and v["trx"].search(title)))


def _s(x):
    return "" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x)


def map_units(units, SK, d, cfg):
    mc = cfg.get("mapping", {})
    gcfg = cfg.get("source", {}).get("units", {}).get("group", {})
    rx = gcfg.get("unit_id_regex")
    ids = units.unit_id.astype(str)
    if rx:
        ex = ids.str.extract(rx)
        units["resource_group"] = ex["resource"].where(ex["resource"].notna(), ids)
        units["seq"] = pd.to_numeric(ex["seq"], errors="coerce").fillna(0).astype(int)
    elif units.resource_id.notna().any():
        units["resource_group"] = units.resource_id.astype(str)
        units["seq"] = pd.to_numeric(units.seq, errors="coerce").fillna(0).astype(int)
    else:
        units["resource_group"] = units.resource_name.astype(str)
        units["seq"] = units.groupby("resource_group").cumcount() + 1
    explicit = read_optional_csv(d / "unit_skill.csv", ["unit_id", "skill_ids", "confidence"])
    emap = {r.unit_id: (r.skill_ids.split("|"), r.confidence or "high") for r in explicit.itertuples()}
    down = mc.get("downgrade_section_regex")
    rows, unmapped = [], []
    for _, r in units.iterrows():
        sec = "" if pd.isna(r["section"]) else str(r["section"])
        how = "explicit"
        if r.unit_id in emap:
            skills, conf = emap[r.unit_id]
        else:
            txt = f"{r['unit_title'] or ''} {sec} {r['resource_name'] or ''}"
            hits = sorted(((len(v["rx"].findall(txt)) if v["rx"] else 0, -i, sid) for i, (sid, v) in enumerate(SK.items())), reverse=True)
            skills = [sid for n, _, sid in hits if n > 0][: mc.get("max_auto_skills", 3)]
            conf, how = "low", "pattern"
            if not skills:
                unmapped.append(dict(unit_id=r.unit_id, resource=r.resource_name, section=sec))
                continue
        if down and conf == "high" and re.search(down, sec, re.I):
            conf = "medium"
        mins = 0.0 if pd.isna(r["minutes"]) else float(r["minutes"])
        for i, s in enumerate(skills):
            if s not in SK:
                raise SystemExit(f"unit {r.unit_id}: unknown skill {s!r} (not in skills.csv)")
            rows.append(dict(unit_id=r.unit_id, resource_group=r.resource_group, seq=int(r.seq), resource_name=r.resource_name,
                             skill_area=r.skill_area, resource_type=r.resource_type, section=sec, skill_id=s, is_primary=int(i == 0),
                             confidence=conf, map_method=how, minutes=mins, minutes_attributed=round(mins / len(skills), 1),
                             difficulty=r.difficulty, role=r.role, url=_s(r["url"]), url_status=_s(r["url_status"]), extra_urls=_s(r["extra_urls"])))
    rsm = pd.DataFrame(rows)
    return rsm, pd.DataFrame(unmapped)


# ------------------------------------------------------------------ content files: which text in the DB belongs to which unit
def norm_url(x):
    x = _s(x).strip().lower()
    x = re.sub(r"^https?://(www\.)?", "", x)
    return x.split("#")[0].split("?")[0].rstrip("/")


def file_table(ch):
    cols = ["file", "source_id", "page_url", "page_title", "chunks", "words", "licence"]
    if not len(ch):
        return pd.DataFrame(columns=cols)
    f = ch.assign(file=ch.chunk_id.astype(str).str.split("#").str[0])
    w = pd.to_numeric(f.words, errors="coerce")
    f["w"] = w.fillna(f["text"].fillna("").astype(str).str.split().str.len())
    g = f.groupby("file", sort=False).agg(source_id=("source_id", "first"), page_url=("page_url", "first"), page_title=("page_title", "first"),
                                          chunks=("chunk_id", "count"), words=("w", "sum"), licence=("licence", "first")).reset_index()
    g["words"] = g.words.astype(int)
    return g[cols]


def link_content(units, files):
    """Attach content files to units. Order of trust: same URL, unit id inside the file name, whole resource when it is one sheet row."""
    rows, url_idx = [], collections.defaultdict(list)
    for f in files.itertuples():
        url_idx[norm_url(f.page_url)].append(f.file)
    ids = sorted(units.unit_id.astype(str), key=len, reverse=True)
    rx = re.compile("|".join(map(re.escape, ids))) if ids else None
    by_id = collections.defaultdict(set)
    if rx:
        for f in files.file:
            for m in set(rx.findall(f)):
                by_id[m].add(f)
    by_src = files.groupby("source_id").file.apply(list).to_dict() if len(files) else {}
    nunits = units.groupby("resource_group").size().to_dict()
    claimed = collections.defaultdict(set)
    for u in units.itertuples():
        urls = [u.url] + _s(u.extra_urls).replace(";", " ").replace(",", " ").split()
        if nunits.get(u.resource_group) == 1 and by_src.get(u.resource_group):
            hit, scope = set(by_src[u.resource_group]), "whole resource"      # one sheet row = the whole resource
        else:
            by_url = {f for x in urls if _s(x).startswith("http") for f in url_idx.get(norm_url(x), [])}
            by_uid = set(by_id.get(u.unit_id, ()))
            hit = by_url | by_uid
            scope = "url + unit id" if by_url and by_uid else ("url" if by_url else ("unit id" if by_uid else ""))
        for f in hit:
            rows.append(dict(unit_id=u.unit_id, file=f, scope=scope)); claimed[u.resource_group].add(f)
    L = pd.DataFrame(rows, columns=["unit_id", "file", "scope"]).merge(files, on="file", how="left")
    # files of a multi-unit resource that no unit claimed
    rest = [dict(resource_group=g, file=f) for g, fl in by_src.items() if nunits.get(g, 0) > 1 for f in fl if f not in claimed[g]]
    R = pd.DataFrame(rest, columns=["resource_group", "file"]).merge(files, on="file", how="left")
    return L, R


def viewer_resources(rsm, L, R, top=8):
    def fl(df):
        d = df.sort_values("words", ascending=False).head(top)
        return [[r.file, int(r.words), _s(r.page_url)] for r in d.itertuples()]
    Lg = {u: g for u, g in L.groupby("unit_id")}
    units = {}
    for _, r in rsm.drop_duplicates("unit_id").iterrows():
        g = Lg.get(r.unit_id)
        units[r.unit_id] = dict(r=r.resource_group, rn=r.resource_name, ty=_s(r.resource_type), sec=_s(r.section), min=int(r.minutes or 0),
                                df=_s(r.difficulty), url=_s(r.url), us=_s(r.url_status),
                                nf=0 if g is None else len(g), w=0 if g is None else int(g.words.sum()), sc="" if g is None else g.scope.iloc[0],
                                fl=[] if g is None else fl(g))
    skillunits = {s: [[r.unit_id, int(r.is_primary), r.confidence] for r in g.itertuples()] for s, g in rsm.groupby("skill_id")}
    resx = {g: dict(nf=len(d), w=int(d.words.sum()), fl=fl(d)) for g, d in R.groupby("resource_group")} if len(R) else {}
    return dict(units=units, skillunits=skillunits, resx=resx)


# ------------------------------------------------------------------ stage 2: teaching-order votes
def numkey(t):
    m = re.match(r"^(\d+(?:\.\d+)*)\.?\s", str(t))
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def order_courses(rsm, ch, SK, cfg):
    oc = cfg.get("order", {})
    exclude = set(oc.get("exclude_resources", []))
    min_units = oc.get("min_units", 6)
    courses, labels = {}, {}
    for g, dd in rsm[rsm.seq > 0].groupby("resource_group"):
        if g in exclude or dd.seq.nunique() < min_units:
            continue
        first = {}
        for _, r in dd.sort_values("seq").iterrows():
            first.setdefault(r.skill_id, (r.seq, f"{r.section[:48]}"))
        courses[g] = first
        labels[g] = str(dd.iloc[0].resource_name)[:40]
    pg = oc.get("pages", {})
    if len(ch) and pg.get("enabled", True):
        sources = pg.get("sources", "auto")
        pages = ch.drop_duplicates("page_url")[["source_id", "page_url", "page_title"]]
        for src, g in pages.groupby("source_id"):
            if sources != "auto" and src not in sources:
                continue
            g = g.copy(); g["key"] = g.page_title.map(numkey)
            if sources == "auto" and (g.key.notna().mean() < pg.get("min_numbered_share", 0.6) or g.key.notna().sum() < pg.get("min_pages", 6)):
                continue
            g = g[g.key.notna()]
            if pg.get("max_chapter") and len(g):
                g = g[g.key.map(lambda k: k[0] <= pg["max_chapter"]).astype(bool)]
            if g.empty:
                print(f"note: {src}: no page titles with chapter numbers, page order skipped for this source")
                continue
            g = g.sort_values("key")
            first, rank = {}, 0
            for _, p in g.iterrows():
                rank += 1
                for sid, v in SK.items():
                    if v["generic"]:
                        continue
                    if title_hit(v, str(p.page_title)):
                        first.setdefault(sid, (rank, str(p.page_title)[:48]))
            courses[f"pages:{src}"] = first
            labels[f"pages:{src}"] = f"{src} (pages in chapter order)"
    votes = collections.defaultdict(list)
    for c, f in courses.items():
        for a, b in itertools.permutations(f, 2):
            if f[a][0] < f[b][0]:
                votes[(a, b)].append((labels[c], f[a][0], f[b][0], f[a][1], f[b][1], c))
    return courses, votes


# ------------------------------------------------------------------ stage 3: supporting text in the content DB
CUE = re.compile(r"\brecall (that|how|the|our|from|what|we|in)\b|\breview (that|how|the|our|what)\b|previous(ly)?\b|earlier|prerequisite|familiar|build(s)? on|we (saw|introduced|discussed|have seen|covered)|as (we|you) (saw|have seen)|in section \d", re.I)
BOUND = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])|\n+")


def sentences(text):
    pos = 0
    for m in BOUND.finditer(text):
        yield text[pos:m.start()]; pos = m.end()
    yield text[pos:]


def best_quote(text, rx):
    cands = []
    for s in sentences(text):
        if not rx.search(s) or not s[:1].isupper():
            continue
        words = list(re.finditer(r"\S+", s))
        if len(words) < 6:
            continue
        st = words[0].start(); en = words[min(len(words), 30) - 1].end()
        q = s[st:en]
        if len(q) < 40 or "\\begin" in q or "\\[" in q or "\\(" in q or "$" in q:
            continue
        cands.append((int(bool(CUE.search(s))), q))
    cands.sort(key=lambda x: -x[0])
    return cands[0] if cands else (0, None)


class Evidence:
    def __init__(self, ch, SK):
        self.ch, self.SK = ch.reset_index(drop=True), SK
        self.text_hit = {s: set() for s in SK}
        self.head_hit = {s: set() for s in SK}
        if not len(self.ch):
            return
        heads = (self.ch.page_title.fillna("") + " | " + self.ch.heading.fillna("")).astype(str)
        for i, (h, t) in enumerate(zip(heads, self.ch["text"].fillna("").astype(str))):
            for s, v in SK.items():
                if v["rx"] is None:
                    continue
                if v["rx"].search(t): self.text_hit[s].add(i)
                if v["rx"].search(h): self.head_hit[s].add(i)

    def find(self, a, b):
        SK = self.SK
        if SK[a]["generic"] or SK[b]["generic"] or SK[a]["rx"] is None:
            return "", "", "none"
        scored = []
        for i in self.head_hit[b] & self.text_hit[a]:
            cue, q = best_quote(str(self.ch.at[i, "text"]), SK[a]["rx"])
            if q is None:
                continue
            scored.append((cue, self.ch.at[i, "page_url"], self.ch.at[i, "chunk_id"], q))
        if not scored:
            return "", "", "none"
        scored.sort(key=lambda x: (-x[0], x[2]))
        seen, picked = set(), []
        for cue, url, cid, q in scored:
            if url in seen:
                continue
            seen.add(url); picked.append((cue, cid, q))
            if len(picked) == 2:
                break
        return "|".join(p[1] for p in picked), picked[0][2], ("source_cue" if picked[0][0] else "source_cooccurrence")


# ------------------------------------------------------------------ stage 4: edges, DAG, reduction
def confidence(k, r, lvl):
    if (k >= 2 and r == 0) or (k >= 1 and r < k and lvl == "source_cue") or (k >= 3 and r * 3 <= k):
        return "high"
    if r > k:
        return "review"
    if (k >= 1 and k > r) or lvl == "source_cue":
        return "medium"
    return "low"


def adjacency(pairs):
    adj = collections.defaultdict(set)
    for a, b in pairs:
        adj[a].add(b)
    return adj


def reach(adj, s, t, skip):
    stack, seen = [s], {s}
    while stack:
        u = stack.pop()
        for v in adj.get(u, ()):
            if (u, v) == skip:
                continue
            if v == t:
                return True
            if v not in seen:
                seen.add(v); stack.append(v)
    return False


def find_cycle(adj, nodes):
    state = {}
    def dfs(u, path):
        state[u] = 1
        for v in sorted(adj.get(u, ())):
            if state.get(v) == 1:
                return path + [u, v]
            if state.get(v) is None:
                c = dfs(v, path + [u])
                if c:
                    return c
        state[u] = 2
        return None
    for s in nodes:
        if state.get(s) is None:
            c = dfs(s, [])
            if c:
                i = c.index(c[-1])
                return c[i:]
    return None


def build_edges(SK, d, cfg, votes, evid):
    seeds = read_optional_csv(d / "edges.csv", ["prereq_skill_id", "skill_id", "strength", "rationale"])
    ac = cfg.get("auto_edges", {})
    edges, seen = [], set()

    def make(a, b, st, why, judged, auto):
        sup, con_ = votes.get((a, b), []), votes.get((b, a), [])
        k, r = len({v[5] for v in sup}), len({v[5] for v in con_})
        ex = sorted(sup, key=lambda v: v[2] - v[1])[:2]
        cid, quote, lvl = evid.find(a, b)
        conf = confidence(k, r, lvl)
        if auto:
            conf = "high" if (k >= 3 and lvl == "source_cue" and r == 0) else ("review" if r > k else "medium")
        return dict(prereq_skill_id=a, skill_id=b, relation="depends_on", strength=st, rationale=why, order_support=k, order_conflict=r,
                    order_examples=" || ".join(f"{v[0]}: '{v[3]}' -> '{v[4]}'" for v in ex), source_chunk_ids=cid, source_quote=quote,
                    evidence_level=lvl, confidence=conf, judged_by=judged, adjudication="", origin="auto" if auto else "curated")

    for r in seeds.itertuples():
        a, b = r.prereq_skill_id, r.skill_id
        if a not in SK or b not in SK:
            raise SystemExit(f"edges.csv: unknown skill in {a} -> {b}")
        if a == b or (a, b) in seen:
            raise SystemExit(f"edges.csv: duplicate or self edge {a} -> {b}")
        seen.add((a, b))
        st = "hard" if r.strength.lower() in ("h", "hard") else "soft"
        edges.append(make(a, b, st, r.rationale, cfg.get("judged_by", "curated edge list + teaching-order votes"), False))
    if ac.get("enabled", False):
        mk, mr = ac.get("min_courses", 3), ac.get("max_conflict", 0)
        for (a, b), v in sorted(votes.items(), key=lambda kv: -len({x[5] for x in kv[1]})):
            k = len({x[5] for x in v}); r = len({x[5] for x in votes.get((b, a), [])})
            if k < mk or r > mr or (a, b) in seen or (b, a) in seen or SK[a]["generic"] or SK[b]["generic"]:
                continue
            e = make(a, b, "soft", f"Taught before in {k} course(s), none teach it the other way round (auto-proposed, needs review).",
                     "pipeline: teaching-order votes only", True)
            if e["evidence_level"] == "source_cue" and k >= mk:
                e["strength"] = "hard"
            seen.add((a, b)); edges.append(e)
    E = pd.DataFrame(edges)
    if E.empty:
        return E, pd.DataFrame(columns=["prereq_skill_id", "skill_id", "strength"]), pd.DataFrame()
    # adjudications for edges where the votes disagree with the curated direction
    adj = read_optional_csv(d / "adjudications.csv", ["prereq_skill_id", "skill_id", "action", "note"])
    # A curator decision is applied whenever the edge exists, whether or not the data still disagrees with it.
    # (Tying it to confidence == "review" meant a decision silently vanished once the disagreeing course left the DB.)
    for r in adj.itertuples():
        m = (E.prereq_skill_id == r.prereq_skill_id) & (E.skill_id == r.skill_id)
        if m.any():
            E.loc[m, "adjudication"] = f"{r.action}: {r.note}"
            E.loc[m & (E.confidence == "review"), "confidence"] = "medium"
            if r.action == "soften":
                E.loc[m, "strength"] = "soft"
    # cycles: curated edges abort the build, auto-proposed edges are dropped weakest-first
    cyc_dropped = []
    while True:
        cyc = find_cycle(adjacency(zip(E.prereq_skill_id, E.skill_id)), list(SK))
        if not cyc:
            break
        pairs = list(zip(cyc[:-1], cyc[1:]))
        autos = [(p, E[(E.prereq_skill_id == p[0]) & (E.skill_id == p[1]) & (E.origin == "auto")]) for p in pairs]
        autos = [(p, df.iloc[0]) for p, df in autos if len(df)]
        if not autos:
            raise SystemExit("CYCLE in curated edges: " + " -> ".join(cyc))
        p, row = min(autos, key=lambda x: x[1].order_support)
        cyc_dropped.append(dict(prereq_skill_id=p[0], skill_id=p[1], reason="dropped to break cycle " + " -> ".join(cyc)))
        E = E[~((E.prereq_skill_id == p[0]) & (E.skill_id == p[1]))].reset_index(drop=True)
    # transitive reduction
    hard_adj = adjacency(zip(E[E.strength == "hard"].prereq_skill_id, E[E.strength == "hard"].skill_id))
    all_adj = adjacency(zip(E.prereq_skill_id, E.skill_id))
    drop = []
    for i, r in E.iterrows():
        e = (r.prereq_skill_id, r.skill_id)
        if reach(hard_adj, e[0], e[1], e) or (r.strength == "soft" and reach(all_adj, e[0], e[1], e)):
            drop.append(i)
    removed = E.loc[drop, ["prereq_skill_id", "skill_id", "strength"]]
    E = E.drop(index=drop).reset_index(drop=True)
    E["needs_review"] = ((E.confidence.isin(["low", "review"])) | (E.origin == "auto")).astype(int)
    return E, removed, pd.DataFrame(cyc_dropped)


def closure(targets, adj):
    rev = collections.defaultdict(set)
    for a, vs in adj.items():
        for v in vs:
            rev[v].add(a)
    seen, stack = set(targets), list(targets)
    while stack:
        u = stack.pop()
        for p in rev.get(u, ()):
            if p not in seen:
                seen.add(p); stack.append(p)
    return seen


# ------------------------------------------------------------------ stage 5: goals, skills table, candidates
def build_goals(SK, E, d):
    G = read_optional_csv(d / "goals.csv", ["goal_id", "label", "objective"])
    T = read_optional_csv(d / "goal_skills.csv", ["goal_id", "skill_id", "priority", "source", "evidence"])
    for r in T.itertuples():
        if r.skill_id not in SK:
            raise SystemExit(f"goal_skills.csv: unknown skill {r.skill_id} in goal {r.goal_id}")
    hard = adjacency(zip(E[E.strength == "hard"].prereq_skill_id, E[E.strength == "hard"].skill_id)) if len(E) else {}
    rows, cl = [], {}
    for g in G.goal_id:
        tg = T[T.goal_id == g]
        targets = list(tg.skill_id)
        cl[g] = closure(targets, hard)
        meta = {r.skill_id: r for r in tg.itertuples()}
        for s in cl[g]:
            if s in meta:
                m = meta[s]
                rows.append(dict(goal_id=g, skill_id=s, kind="target", priority=m.priority or "must", source=m.source, evidence=m.evidence))
            else:
                rows.append(dict(goal_id=g, skill_id=s, kind="prerequisite", priority="prerequisite", source="graph (must-precede closure)", evidence=""))
    return G, pd.DataFrame(rows, columns=["goal_id", "skill_id", "kind", "priority", "source", "evidence"]), cl, T


def page_map(ch, SK):
    rows = []
    if not len(ch):
        return pd.DataFrame(columns=["source_id", "page_url", "page_title", "skill_id", "score"]), 0
    pages = ch.drop_duplicates("page_url")[["source_id", "page_url", "page_title"]]
    by = ch.groupby("page_url")
    for _, p in pages.iterrows():
        g = by.get_group(p.page_url)
        heads = " ; ".join(sorted({x for h in g.heading.dropna() for x in str(h).split(" > ")}))
        sc = {}
        for sid, v in SK.items():
            if v["generic"] or v["rx"] is None:
                continue
            t = 3 if title_hit(v, str(p.page_title)) else 0
            hc = len(v["rx"].findall(heads))
            if t or hc >= 2:
                sc[sid] = t + min(hc, 3)
        for sid, s in sorted(sc.items(), key=lambda x: -x[1])[:3]:
            rows.append(dict(source_id=p.source_id, page_url=p.page_url, page_title=p.page_title, skill_id=sid, score=s))
    return pd.DataFrame(rows, columns=["source_id", "page_url", "page_title", "skill_id", "score"]), len(pages)


def build_skills(SK, rsm, PM, core):
    # core=None means goals are switched off: no tier is assigned
    rc = rsm.groupby("skill_id").resource_name.nunique() if len(rsm) else pd.Series(dtype=int)
    uc = rsm.groupby("skill_id").unit_id.nunique() if len(rsm) else pd.Series(dtype=int)
    mn = rsm.groupby("skill_id").minutes_attributed.sum() if len(rsm) else pd.Series(dtype=float)
    tc = rsm.groupby("skill_id").resource_type.nunique() if len(rsm) else pd.Series(dtype=int)
    pp = PM.groupby("skill_id").page_url.nunique() if len(PM) else pd.Series(dtype=int)
    ts = PM.groupby("skill_id").source_id.nunique() if len(PM) else pd.Series(dtype=int)
    # unit-linked content: files per skill, and reading-time estimate when the sheet has no minutes
    if len(rsm) and "content_files" in rsm:
        uf = rsm[rsm.content_files > 0].groupby("skill_id").unit_id.nunique()
        wd = rsm[rsm.content_files > 0].drop_duplicates(["skill_id", "unit_id"]).groupby("skill_id").content_words.sum()
    else:
        uf, wd = pd.Series(dtype=int), pd.Series(dtype=float)
    return pd.DataFrame([dict(skill_id=s["id"], label=s["label"], domain=s["domain"], description=s["desc"], level=s["level"],
                              tier="" if core is None else ("core" if s["id"] in core else "extended"), n_resources=int(rc.get(s["id"], 0)), n_units=int(uc.get(s["id"], 0)),
                              n_resource_types=int(tc.get(s["id"], 0)), minutes_total=int(round(mn.get(s["id"], 0))) or int(round(wd.get(s["id"], 0) / 230)),
                              n_text_pages=max(int(pp.get(s["id"], 0)), int(uf.get(s["id"], 0))), n_text_sources=int(ts.get(s["id"], 0))) for s in SK.values()])


def candidates(votes, SK, E, limit=40):
    have = {(a, b) for a, b in zip(E.prereq_skill_id, E.skill_id)}
    adj = adjacency(have)
    out = []
    for (a, b), v in votes.items():
        k = len({x[5] for x in v}); r = len({x[5] for x in votes.get((b, a), [])})
        if k >= 3 and r == 0 and not SK[a]["generic"] and not SK[b]["generic"] and (a, b) not in have:
            if reach(adj, a, b, None) or reach(adj, b, a, None):
                continue
            ex = sorted(v, key=lambda x: x[2] - x[1])[0]
            out.append(dict(prereq_skill_id=a, skill_id=b, courses_agreeing=k, courses_disagreeing=r, example=f"{ex[0]}: '{ex[3]}' -> '{ex[4]}'"))
    return pd.DataFrame(out).sort_values("courses_agreeing", ascending=False).head(limit) if out else pd.DataFrame()


# ------------------------------------------------------------------ outputs
SCHEMA = """
create table skills(skill_id text primary key, label text not null, domain text not null, description text, level integer, tier text,
  n_resources integer, n_units integer, n_resource_types integer, minutes_total integer, n_text_pages integer, n_text_sources integer);
create table skill_prerequisites(prereq_skill_id text not null references skills(skill_id), skill_id text not null references skills(skill_id),
  relation text, strength text, rationale text, order_support integer, order_conflict integer, order_examples text, source_chunk_ids text,
  source_quote text, evidence_level text, confidence text, judged_by text, adjudication text, origin text, needs_review integer,
  primary key(prereq_skill_id, skill_id));
create table resource_skill_map(unit_id text, resource_name text, skill_area text, resource_type text, section text, skill_id text references skills(skill_id),
  is_primary integer, confidence text, map_method text, minutes real, minutes_attributed real, difficulty text, role text,
  url text, url_status text, extra_urls text, content_scope text, content_files integer, content_words integer, primary key(unit_id, skill_id));
create table unit_content(unit_id text, file text, scope text, source_id text, page_url text, page_title text, chunks integer, words integer, licence text);
create table page_skill_map(source_id text, page_url text, page_title text, skill_id text references skills(skill_id), score integer, primary key(page_url, skill_id));
create table goals(goal_id text primary key, label text, objective text);
create table goal_skills(goal_id text references goals(goal_id), skill_id text references skills(skill_id), kind text, priority text, source text, evidence text,
  primary key(goal_id, skill_id));
create index idx_psm_skill on page_skill_map(skill_id);
"""


def _clean(x):
    return None if (isinstance(x, float) and pd.isna(x)) else (x.item() if hasattr(x, "item") else x)


def write_db(path, tables, source_db=None, copy_source=False):
    if copy_source and source_db:
        shutil.copyfile(source_db, path); os.chmod(path, 0o644)
    elif os.path.exists(path):
        os.remove(path)
    c = sqlite3.connect(path)
    for t in tables:
        c.execute(f"drop table if exists {t}")
    c.executescript(SCHEMA)
    for t, frame in tables.items():
        cols = list(frame.columns)
        if not cols:
            continue
        c.executemany(f"insert into {t}({','.join(cols)}) values({','.join('?' * len(cols))})",
                      [tuple(_clean(x) for x in row) for row in frame.itertuples(index=False)])
    c.commit()
    bad = c.execute("pragma foreign_key_check").fetchall()
    c.close()
    if bad:
        raise SystemExit(f"foreign key violations: {bad[:5]}")


def annotate_xlsx(src, out, unit_col, rsm):
    import openpyxl
    wb = openpyxl.load_workbook(src)
    ws = wb[wb.sheetnames[0]]
    hdr = [c.value for c in ws[1]]
    ix = hdr.index(unit_col) + 1
    n0 = len(hdr)
    for j, name in enumerate(["Skill_ID_Primary", "Skill_IDs", "Skill_Map_Confidence"], start=1):
        ws.cell(row=1, column=n0 + j, value=name)
    by = {u: g for u, g in rsm.groupby("unit_id")}
    for i in range(2, ws.max_row + 1):
        u = ws.cell(row=i, column=ix).value
        if u in by:
            g = by[u].sort_values("is_primary", ascending=False)
            ws.cell(row=i, column=n0 + 1, value=g.iloc[0].skill_id)
            ws.cell(row=i, column=n0 + 2, value="|".join(g.skill_id))
            ws.cell(row=i, column=n0 + 3, value=g.iloc[0].confidence)
    wb.save(out)


def quality_report(cfg, M, S, E, unmapped, GS, T, out):
    L = [f"# Quality report: {cfg.get('title', cfg.get('name', 'graph'))}", ""]
    L += [f"- Skills: {M['n_skills']}   Edges: {M['n_edges']} ({M['hard']} hard, {M['soft']} soft)   Transitive edges removed: {M['removed']}",
          f"- Edge confidence: {M['conf']}", f"- Edge evidence: {M['evid']}",
          f"- Courses used for teaching-order votes: {M['courses']}",
          f"- Units mapped to skills: {M['units_mapped']} of {M['units_total']} ({M['units_pattern_mapped']} by pattern only, needs review)", ""]
    L.append("## Needs attention")
    if len(unmapped): L.append(f"- {len(unmapped)} units have no skill: see unmapped_units.csv")
    if M["skills_lt2_resources"]: L.append(f"- {len(M['skills_lt2_resources'])} skills have fewer than 2 resources: {', '.join(M['skills_lt2_resources'])}")
    if M["skills_zero_units"]: L.append(f"- {len(M['skills_zero_units'])} skills have no unit at all: {', '.join(M['skills_zero_units'])}")
    L.append(f"- Content in the DB: {M['units_with_text']} of {M['units_total']} units and {M['resources_with_text']} of {M['resources_total']} resources have at least one text file linked ({M['units_by_scope']})")
    L.append(f"- {M['edges_needing_review']} edges need review (low confidence, disputed or auto-proposed): see edges_needing_review.csv")
    L.append(f"- {M['edges_no_text_evidence']} edges have no quote from the content DB; {M['skills_without_text']} skills have no text in the DB")
    if M["goals_unsourced"]: L.append(f"- {M['goals_unsourced']} goal-skill rows have no source recorded; add one in goal_skills.csv")
    if M["n_cands"]: L.append(f"- {M['n_cands']} edges are supported by 3+ courses but missing from the edge list: see edge_candidates_to_review.csv")
    if M["goal_sizes"]:
        L += ["", "## Goals", "| Goal | Target skills | With prerequisites |", "| --- | --- | --- |"]
        for g, v in M["goal_sizes"].items():
            L.append(f"| {g} | {v['targets']} | {v['with_prereqs']} |")
    Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ orchestration
def build(domain_dir, out_dir, units_path=None, chunks_path=None, extra_chunks_path=None, extra_sources=None):
    cfg = load_config(domain_dir)
    d = cfg["_dir"]
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    SK = load_skills(d)
    src = cfg.get("source", {})
    units = read_table(src.get("units"), d, UNIT_COLS, units_path)
    ch = read_table(src.get("chunks"), d, CHUNK_COLS, chunks_path)
    # Optional supplement: take the chunks of some sources from a second DB (read-only), replacing that source in the main DB.
    ex = dict(src.get("chunks_extra") or {})
    if extra_chunks_path or ex:
        spec = {**src.get("chunks", {}), **ex}
        use = list(extra_sources or ex.get("replace_sources", []))
        if not use:
            raise SystemExit("chunks_extra needs replace_sources (list of source ids) or --extra-sources")
        extra = read_table(spec, d, CHUNK_COLS, extra_chunks_path)
        extra = extra[extra.source_id.isin(use)]
        missing = [u for u in use if u not in set(extra.source_id)]
        ch = pd.concat([ch[~ch.source_id.isin(use)], extra], ignore_index=True)
        print(f"supplement: {len(extra)} chunks from {extra.source_id.nunique()} sources replaced those in the main DB" + (f" (not found in supplement: {missing})" if missing else ""))
    if len(units) == 0:
        print("WARNING: no units loaded (check [source.units] in domain.toml)")
    print(f"skills {len(SK)} | units {len(units)} | content chunks {len(ch)}")
    rsm, unmapped = map_units(units, SK, d, cfg)
    print(f"units mapped {rsm.unit_id.nunique()} of {len(units)} | map rows {len(rsm)} | unmapped {len(unmapped)}")
    courses, votes = order_courses(rsm, ch, SK, cfg)
    print(f"courses used for order votes: {len(courses)}")
    evid = Evidence(ch, SK)
    E, removed, cyc = build_edges(SK, d, cfg, votes, evid)
    print(f"edges {len(E)} | transitive removed {len(removed)} | cycle drops {len(cyc)}")
    goals_on = cfg.get("goals", {}).get("enabled", True)
    if goals_on:
        G, GS, cl, T = build_goals(SK, E, d)
        core_goals = cfg.get("core_goals") or list(cl)
        core = set().union(*[cl[g] for g in core_goals if g in cl]) if cl else set()
    else:
        G = pd.DataFrame(columns=["goal_id", "label", "objective"]); GS = pd.DataFrame(columns=["goal_id", "skill_id", "kind", "priority", "source", "evidence"])
        T = pd.DataFrame(columns=["goal_id", "skill_id", "priority", "source", "evidence"]); cl, core = {}, None
    files = file_table(ch)
    L, R = link_content(units, files)
    PM, n_pages = page_map(ch, SK)
    cm = L.groupby("unit_id").agg(content_scope=("scope", "first"), content_files=("file", "count"), content_words=("words", "sum"))
    rsm = rsm.merge(cm, left_on="unit_id", right_index=True, how="left")
    rsm["content_scope"] = rsm.content_scope.fillna("none"); rsm["content_files"] = rsm.content_files.fillna(0).astype(int); rsm["content_words"] = rsm.content_words.fillna(0).astype(int)
    S = build_skills(SK, rsm, PM, core)
    CAND = candidates(votes, SK, E) if len(E) else pd.DataFrame()

    rs_out = rsm.drop(columns=["resource_group", "seq"])
    S.to_csv(out / "skills.csv", index=False); E.to_csv(out / "skill_prerequisites.csv", index=False)
    rs_out.to_csv(out / "resource_skill_map.csv", index=False); PM.to_csv(out / "page_skill_map.csv", index=False)
    if goals_on:
        GS.to_csv(out / "goal_skills.csv", index=False); G.to_csv(out / "goals.csv", index=False)
    L.to_csv(out / "unit_content_files.csv", index=False)
    if len(R): R.to_csv(out / "resource_files_not_matched_to_a_unit.csv", index=False)
    removed.to_csv(out / "edges_removed_as_transitive.csv", index=False)
    if len(cyc): cyc.to_csv(out / "edges_dropped_for_cycles.csv", index=False)
    if len(unmapped): unmapped.to_csv(out / "unmapped_units.csv", index=False)
    if len(CAND): CAND.to_csv(out / "edge_candidates_to_review.csv", index=False)
    if len(E): E[E.needs_review == 1].to_csv(out / "edges_needing_review.csv", index=False)

    oc = cfg.get("output", {})
    srcdb = chunks_path or (str(d / src["chunks"]["path"]) if src.get("chunks", {}).get("kind") == "sqlite" else None)
    write_db(str(out / "graph.db"), dict(skills=S, skill_prerequisites=E, resource_skill_map=rs_out, page_skill_map=PM, goals=G, goal_skills=GS, unit_content=L),
             source_db=srcdb, copy_source=oc.get("copy_source_db", False))
    qp = d / "questions.csv"                         # accepted question bank goes into the same database
    if qp.exists() and len(pd.read_csv(qp)):
        con = sqlite3.connect(str(out / "graph.db")); pd.read_csv(qp).to_sql("questions", con, if_exists="replace", index=False); con.close()
    uspec = src.get("units", {})
    if oc.get("annotate_units_xlsx") and uspec.get("kind") == "xlsx":
        up = units_path or str(d / uspec["path"])
        annotate_xlsx(up, str(out / "units_with_skills.xlsx"), uspec["columns"]["unit_id"], rsm)

    M = dict(n_skills=len(S), n_edges=len(E), hard=int((E.strength == "hard").sum()) if len(E) else 0, soft=int((E.strength == "soft").sum()) if len(E) else 0,
             removed=len(removed), conf=E.confidence.value_counts().to_dict() if len(E) else {}, evid=E.evidence_level.value_counts().to_dict() if len(E) else {},
             core=len(core) if core else 0, tiers=S.tier.value_counts().to_dict(), courses=len(courses),
             goal_sizes={g: dict(targets=int((T.goal_id == g).sum()), with_prereqs=len(cl[g])) for g in cl},
             skills_lt2_resources=S[S.n_resources < 2].skill_id.tolist(), skills_zero_units=S[S.n_units == 0].skill_id.tolist(),
             map_conf=rsm.drop_duplicates("unit_id").confidence.value_counts().to_dict(),
             units_total=len(units), units_mapped=int(rsm.unit_id.nunique()), units_pattern_mapped=int((rsm.drop_duplicates("unit_id").map_method == "pattern").sum()),
             pages_mapped=int(PM.page_url.nunique()) if len(PM) else 0, pages_total=int(n_pages), n_cands=len(CAND),
             text_skills=int((S.n_text_pages > 0).sum()), skills_without_text=int((S.n_text_pages == 0).sum()),
             edges_needing_review=int(E.needs_review.sum()) if len(E) else 0,
             units_with_text=int((cm.content_files > 0).sum()), units_by_scope=cm.content_scope.value_counts().to_dict(),
             resources_with_text=int(rsm[rsm.content_files > 0].resource_group.nunique()), resources_total=int(rsm.resource_group.nunique()),
             edges_no_text_evidence=int((E.evidence_level == "none").sum()) if len(E) else 0,
             goals_unsourced=int((T.source.fillna("").str.strip().eq("") | T.source.fillna("").str.contains("no external source")).sum()) if len(T) else 0)
    json.dump(M, open(out / "_metrics.json", "w"), indent=1, default=str)
    quality_report(cfg, M, S, E, unmapped, GS, T, out / "quality_report.md")

    from gb_viewer import write_viewer
    write_viewer(
        S, E, GS, G, cfg.get("title", cfg.get("name", "Skill graph")),
        out / "skill_graph_viewer.html", viewer_resources(rsm, L, R),
        orientation=cfg.get("output", {}).get("viewer_orientation", "top_to_bottom"),
    )
    return M
