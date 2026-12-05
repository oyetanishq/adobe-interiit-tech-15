"""Stages 2-4 PROPOSE: skills -> unit->skill map -> prerequisite edges. Used when starting a new domain (SDE, product, ...).

Each stage writes <work>/*_proposed.csv. The LLM only chooses among things the code gives it; the code rejects anything outside
the closed lists, and edges must carry a quote that literally occurs in the cited content chunk. A human copies accepted rows into
skills.csv / unit_skill.csv / edges.csv (that human step is what makes the result reviewable and reproducible).
"""
import collections, math, re
from pathlib import Path
import pandas as pd
import gb
from gb_llm import LLM, parse_json

SYS_JSON = "You are a careful curriculum analyst. Reply with JSON only, no commentary."
WORD = re.compile(r"[a-z][a-z0-9+#]{2,}")
STOP = set("the and for with from into that this are you your how what why using use introduction intro part lecture lesson chapter week unit course video lab review overview basics basic".split())


def toks(s):
    return [w for w in WORD.findall(str(s).lower()) if w not in STOP]


class Tfidf:
    def __init__(self, docs):
        self.df = collections.Counter(w for d in docs for w in set(toks(d))); self.n = len(docs)

    def vec(self, s):
        c = collections.Counter(toks(s)); v = {w: (1 + math.log(n)) * math.log((1 + self.n) / (1 + self.df.get(w, 0)) + 1) for w, n in c.items()}
        z = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / z for w, x in v.items()}

    @staticmethod
    def cos(a, b):
        return sum(x * b.get(w, 0) for w, x in a.items())


# ---------------------------------------------------------------- skills
def propose_skills(domain_dir, work, units_path=None):
    cfg = gb.load_config(domain_dir); d = cfg["_dir"]
    units = gb.read_table(cfg["source"]["units"], d, gb.UNIT_COLS, units_path)
    t = units.assign(section=units.section.fillna("")).groupby(["resource_name", "section"]).size().reset_index(name="n")
    titles = [f"{r.resource_name} :: {r.section}" for r in t.itertuples()]
    sc = cfg.get("skills", {}); lo, hi = sc.get("target_min", 40), sc.get("target_max", 120)
    domains = sc.get("domains", [])
    # deterministic baseline: frequent title phrases (shows what the data itself is about, needs no LLM)
    bg = collections.Counter()
    for s in t.section:
        w = toks(s)
        for i in range(len(w) - 1): bg[" ".join(w[i:i + 2])] += 1
    pd.DataFrame([(k, v) for k, v in bg.most_common(150) if v >= 3], columns=["phrase", "titles"]).to_csv(Path(work) / "skills_candidate_phrases.csv", index=False)
    llm = LLM(cfg, work); out = []
    B = 160
    for bi in range(0, len(titles), B):
        batch = titles[bi:bi + B]
        user = (f"Below are {len(batch)} unit titles (resource :: unit) from a '{cfg.get('name')}' curriculum.\n"
                f"Propose atomic, teachable SKILLS (a student could be tested on one) that cover these units. Aim for roughly {lo}-{hi} skills for the whole curriculum, so be coarse enough to merge near-duplicates.\n"
                + (f"domain must be one of: {domains}.\n" if domains else "domain: a short label of your choice, at most 12 distinct labels.\n") +
                'Return a JSON array of {"skill_id": snake_case, "label": str, "domain": str, "level": 1-4 (1 = entry), "description": one sentence, '
                '"patterns": a regex of lowercase phrases (a|b|c) that identify unit titles teaching it}.\n\nTITLES:\n' + "\n".join(batch))
        r = parse_json(llm.ask(f"skills_batch{bi // B:02d}", SYS_JSON, user))
        if r: out += r
    llm.report()
    rows, seen = [], set()
    for s in out:                                    # validation: closed schema, unique ids, patterns must compile
        try:
            sid = re.sub(r"[^a-z0-9_]", "_", str(s["skill_id"]).lower()).strip("_")
            if not sid or sid in seen: continue
            re.compile(s.get("patterns", "") or "x")
            seen.add(sid)
            rows.append(dict(skill_id=sid, label=s["label"], domain=s.get("domain", ""), level=int(s.get("level", 1)), description=s.get("description", ""),
                             patterns=s.get("patterns", ""), title_patterns="", generic=0))
        except (KeyError, re.error, ValueError):
            continue
    if rows:
        pd.DataFrame(rows).to_csv(Path(work) / "skills_proposed.csv", index=False)
        print(f"skills_proposed.csv: {len(rows)} skills. Review (merge/rename/delete), then save as {d/'skills.csv'}")
        if len(rows) > hi * 1.5: print(f"note: {len(rows)} is well above the target {hi}; merge near-duplicates before accepting")
    return rows


# ---------------------------------------------------------------- units -> skills
def propose_units(domain_dir, work, units_path=None, chunks_path=None, topk=8):
    cfg = gb.load_config(domain_dir); d = cfg["_dir"]
    SK = gb.load_skills(d)
    units = gb.read_table(cfg["source"]["units"], d, gb.UNIT_COLS, units_path)
    ch = gb.read_table(cfg["source"].get("chunks"), d, gb.CHUNK_COLS, chunks_path)
    explicit = gb.read_optional_csv(d / "unit_skill.csv", ["unit_id", "skill_ids", "confidence"])
    done = set(explicit.unit_id)
    first = ch.groupby("source_id").text.apply(lambda s: " ".join(str(x)[:400] for x in s.head(2))).to_dict() if len(ch) else {}
    skill_docs = {s: f"{v['label']} {v['desc']} {(v['rx'].pattern if v['rx'] else '')}" for s, v in SK.items()}
    tf = Tfidf(list(skill_docs.values())); sv = {s: tf.vec(x) for s, x in skill_docs.items()}
    llm = LLM(cfg, work); rows = []; todo = []
    for u in units.itertuples():
        if u.unit_id in done: continue
        txt = f"{u.resource_name} {u.section} {u.unit_title or ''}"
        uv = tf.vec(txt + " " + first.get(u.resource_id or "", "")[:300])
        cand = sorted(((tf.cos(uv, v), s) for s, v in sv.items()), reverse=True)[:topk]
        pat = [s for s, v in SK.items() if v["rx"] and v["rx"].search(txt)]
        todo.append((u.unit_id, txt, cand, pat))
    B = 60
    for bi in range(0, len(todo), B):
        batch = todo[bi:bi + B]; menu = {}
        for _, _, cand, _ in batch:
            for _, s in cand: menu[s] = SK[s]["label"]
        user = ("For each unit choose the 1-3 skills it teaches, ONLY from the skill list. If none fits answer []. Never invent ids.\n"
                'Return JSON {"UNIT_ID": ["skill_id", ...]}.\n\nSKILLS:\n' + "\n".join(f"{k}: {v}" for k, v in menu.items()) +
                "\n\nUNITS:\n" + "\n".join(f"{uid}: {txt}  (candidates: {', '.join(s for _, s in cand[:5])})" for uid, txt, cand, _ in batch))
        resp = parse_json(llm.ask(f"units_batch{bi // B:03d}", SYS_JSON, user)) or {}
        for uid, txt, cand, pat in batch:
            lv = [s for s in (resp.get(uid) or []) if s in SK]       # closed vocabulary
            top = cand[0]
            tfidf = [s for sc, s in cand[:3] if sc >= 0.12]
            if lv:
                agree = set(lv) & (set(tfidf) | set(pat))
                chosen, conf, how = lv[:3], ("medium" if agree else "low"), "llm" + ("+tfidf/pattern" if agree else "")
            elif pat:
                chosen, conf, how = pat[:3], "low", "pattern"
            elif tfidf:
                chosen, conf, how = tfidf[:2], "low", "tfidf"
            else:
                chosen, conf, how = [], "", "unmapped"
            rows.append(dict(unit_id=uid, skill_ids="|".join(chosen), confidence=conf, method=how, tfidf_top=top[1], tfidf_score=round(top[0], 3)))
    llm.report()
    if rows and (not llm.pending or llm.provider == "litellm"):
        P = pd.DataFrame(rows); P.to_csv(Path(work) / "unit_skill_proposed.csv", index=False)
        print(f"unit_skill_proposed.csv: {len(P)} units | {P.method.value_counts().to_dict()} | no confidence 'high' is ever auto-assigned")
    elif rows:                                     # prompt-pack mode without replies: still give the deterministic part
        P = pd.DataFrame(rows); P.to_csv(Path(work) / "unit_skill_proposed.csv", index=False)
        print(f"unit_skill_proposed.csv written from pattern+TF-IDF only ({P.method.value_counts().to_dict()}); add LLM replies to refine")
    return rows


# ---------------------------------------------------------------- edges
def propose_edges(domain_dir, work, units_path=None, chunks_path=None):
    cfg = gb.load_config(domain_dir); d = cfg["_dir"]
    SK = gb.load_skills(d)
    units = gb.read_table(cfg["source"]["units"], d, gb.UNIT_COLS, units_path)
    ch = gb.read_table(cfg["source"].get("chunks"), d, gb.CHUNK_COLS, chunks_path)
    rsm, _ = gb.map_units(units, SK, d, cfg)
    _, votes = gb.order_courses(rsm, ch, SK, cfg)
    ev = gb.Evidence(ch, SK)
    ac = cfg.get("auto_edges", {}); mk = ac.get("min_courses", 3); mx = cfg.get("edges_proposal", {}).get("max_pairs", 300)
    have = gb.read_optional_csv(d / "edges.csv", ["prereq_skill_id", "skill_id", "strength", "rationale"])
    seen = set(zip(have.prereq_skill_id, have.skill_id))
    cand = []
    for (a, b), v in votes.items():
        k = len({x[5] for x in v}); r = len({x[5] for x in votes.get((b, a), [])})
        if k >= mk and k > r and (a, b) not in seen and (b, a) not in seen and not SK[a]["generic"] and not SK[b]["generic"]:
            cand.append((k, r, a, b))
    cand.sort(reverse=True); cand = cand[:mx]
    chunk_text = dict(zip(ch.chunk_id, ch.text.fillna("")))
    llm = LLM(cfg, work); rows = []
    B = 25
    for bi in range(0, len(cand), B):
        batch = cand[bi:bi + B]; items = []
        for k, r, a, b in batch:
            cid, quote, lvl = ev.find(a, b)
            ctx = chunk_text.get(cid.split("|")[0], "")[:900] if cid else ""
            items.append(dict(k=k, r=r, a=a, b=b, cid=cid.split("|")[0] if cid else "", ctx=ctx))
        user = ('For each pair decide whether skill A is a PREREQUISITE of skill B. "must" = B cannot be understood without A; "helpful" = A makes B easier but is not required; '
                '"none" = unrelated; "reverse" = B is needed for A. If the text excerpt supports your answer, copy ONE exact sentence from it into "quote" (verbatim, else ""). '
                'Return JSON [{"pair": "A>B", "verdict": "must|helpful|none|reverse", "quote": str, "why": one sentence}].\n\n' +
                "\n\n".join(f"PAIR {i['a']}>{i['b']}\nA = {SK[i['a']]['label']}: {SK[i['a']]['desc']}\nB = {SK[i['b']]['label']}: {SK[i['b']]['desc']}\n"
                            f"Taught A-before-B in {i['k']} course(s), B-before-A in {i['r']}.\nEXCERPT [{i['cid']}]: {i['ctx']}" for i in items))
        resp = parse_json(llm.ask(f"edges_batch{bi // B:03d}", SYS_JSON, user)) or []
        got = {x.get("pair"): x for x in resp if isinstance(x, dict)}
        for i in items:
            x = got.get(f"{i['a']}>{i['b']}")
            verdict = x.get("verdict") if x else ""
            q = (x.get("quote") or "").strip() if x else ""
            grounded = bool(q) and re.sub(r"\s+", " ", q).lower() in re.sub(r"\s+", " ", i["ctx"]).lower()   # quote must exist in the text we supplied
            rows.append(dict(prereq_skill_id=i["a"], skill_id=i["b"], strength={"must": "hard", "helpful": "soft"}.get(verdict, ""), llm_verdict=verdict,
                             rationale=(x or {}).get("why", ""), order_support=i["k"], order_conflict=i["r"], chunk_id=i["cid"] if grounded else "",
                             quote=q if grounded else "", quote_grounded=int(grounded), quote_rejected=q if (q and not grounded) else ""))
    llm.report()
    if rows:
        P = pd.DataFrame(rows)
        # code decides what is eligible: a model verdict alone never makes an edge; it needs order support AND (verdict in must/helpful)
        P["eligible"] = (P.strength != "").astype(int)
        P.sort_values(["eligible", "order_support"], ascending=False).to_csv(Path(work) / "edges_proposed.csv", index=False)
        print(f"edges_proposed.csv: {len(P)} candidate pairs, {int(P.eligible.sum())} eligible, {int(P.quote_grounded.sum())} with a verified quote, "
              f"{int((P.quote_rejected != '').sum())} invented quotes rejected. Accept rows by copying prereq_skill_id,skill_id,strength,rationale into {d/'edges.csv'}")
    return rows
