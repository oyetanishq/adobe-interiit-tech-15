"""Edge validation: draw a labelling sample for teammates, then score their labels against the graph.

A fraction of the sample are decoys (a real edge with its direction reversed). A labeller who rejects decoys and accepts real edges
is giving a usable signal; one who accepts everything is not.
Labels: must (A must be learned before B), helpful (A helps but is not required), reverse (B should come before A), unrelated.
"""
import random
import pandas as pd

LABELS = ["must", "helpful", "reverse", "unrelated"]


def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"), float("nan"))
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return round((c - h) / d, 3), round((c + h) / d, 3)


def _arms(S, E, rng, n_each):
    """Baseline arms: similarity (non-edge pairs with the most similar descriptions) and random non-edges."""
    import re, math, collections
    tok = lambda t: re.findall(r"[a-z]{3,}", t.lower())
    docs = {s: collections.Counter(tok(f"{r.label} {r.description}")) for s, r in S.iterrows()}
    df = collections.Counter(w for c in docs.values() for w in c); N = len(docs)
    vec = {s: {w: n * math.log(N / df[w]) for w, n in c.items()} for s, c in docs.items()}
    nrm = {s: math.sqrt(sum(x * x for x in v.values())) or 1 for s, v in vec.items()}
    have = set(zip(E.prereq_skill_id, E.skill_id)); have |= {(b, a) for a, b in have}
    ids = list(S.index); sims = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if (a, b) in have: continue
            sims.append((sum(x * vec[b].get(w, 0) for w, x in vec[a].items()) / (nrm[a] * nrm[b]), a, b))
    sims.sort(reverse=True)
    sim = [(a, b) if rng.random() < .5 else (b, a) for _, a, b in sims[:max(n_each * 3, 10)]]
    sim = rng.sample(sim, min(n_each, len(sim)))
    pool = [(a, b) for _, a, b in sims[len(sims) // 2:]]
    rnd = [(a, b) if rng.random() < .5 else (b, a) for a, b in rng.sample(pool, min(n_each, len(pool)))]
    return sim, rnd


def sample(out_dir, n=40, seed=7, decoy_share=0.25, arm_share=0.12):
    out_dir = str(out_dir)
    E = pd.read_csv(f"{out_dir}/skill_prerequisites.csv").fillna("")
    S = pd.read_csv(f"{out_dir}/skills.csv").set_index("skill_id")
    rng = random.Random(seed)
    n_dec = round(n * decoy_share); n_real = min(n - n_dec, len(E))
    # stratify real edges by confidence, largest-remainder allocation
    groups = {c: g.index.tolist() for c, g in E.groupby("confidence")}
    quota = {c: n_real * len(ix) / len(E) for c, ix in groups.items()}
    take = {c: int(q) for c, q in quota.items()}
    for c in sorted(quota, key=lambda c: quota[c] - take[c], reverse=True)[: n_real - sum(take.values())]:
        take[c] += 1
    real = [i for c, ix in groups.items() for i in rng.sample(ix, min(take[c], len(ix)))]
    pairs = {(E.at[i, "prereq_skill_id"], E.at[i, "skill_id"]) for i in E.index}
    rest = [i for i in E.index if i not in real]
    decoy = [i for i in rng.sample(rest, min(n_dec, len(rest))) if (E.at[i, "skill_id"], E.at[i, "prereq_skill_id"]) not in pairs]
    sim, rnd = _arms(S, E, rng, round(n * arm_share))
    items = [(a, b, "sim", -1) for a, b in sim] + [(a, b, "rand", -1) for a, b in rnd] + [(E.at[i, "prereq_skill_id"], E.at[i, "skill_id"], "real", i) for i in real] + \
            [(E.at[i, "skill_id"], E.at[i, "prereq_skill_id"], "decoy", i) for i in decoy]
    rng.shuffle(items)
    sheet, key = [], []
    for k, (a, b, kind, i) in enumerate(items, 1):
        pid = f"P{k:03d}"
        sheet.append(dict(pair_id=pid, skill_a=S.at[a, "label"], a_description=S.at[a, "description"], skill_b=S.at[b, "label"],
                          b_description=S.at[b, "description"], question="Must A be learned before B?", label=""))
        key.append(dict(pair_id=pid, kind=kind, prereq_skill_id=a, skill_id=b, graph_strength=E.at[i, "strength"] if kind == "real" else "",
                        confidence=E.at[i, "confidence"] if kind == "real" else ""))
    pd.DataFrame(sheet).to_csv(f"{out_dir}/label_sheet.csv", index=False)
    pd.DataFrame(key).to_csv(f"{out_dir}/label_key.csv", index=False)
    with open(f"{out_dir}/label_instructions.txt", "w") as f:
        f.write("For each row fill the label column with one of:\n"
                "  must      A has to be learned before B\n  helpful   A helps but B can be learned without it\n"
                "  reverse   B should be learned before A\n  unrelated neither needs the other\n"
                "Label independently, do not discuss. Each person fills their own copy of label_sheet.csv.\n")
    return len(real), len(decoy) + len(sim) + len(rnd)


def kappa(a, b):
    n = len(a)
    if n == 0: return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in LABELS)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def score(out_dir, label_files):
    key = pd.read_csv(f"{out_dir}/label_key.csv").fillna("")
    rep, per = [], []
    for f in label_files:
        L = pd.read_csv(f).fillna("")
        L["label"] = L["label"].str.strip().str.lower()
        bad = L[~L.label.isin(LABELS)]
        if len(bad): raise SystemExit(f"{f}: {len(bad)} rows without a valid label ({LABELS})")
        m = key.merge(L[["pair_id", "label"]], on="pair_id")
        per.append(m.set_index("pair_id").label)
        real, dec = m[m.kind == "real"], m[m.kind == "decoy"]
        agree = real.label.isin(["must", "helpful"])
        exact = ((real.graph_strength == "hard") & (real.label == "must")) | ((real.graph_strength == "soft") & (real.label == "helpful"))
        row = dict(file=str(f), real_edges=len(real), direction_agreement=round(agree.mean(), 3), exact_strength_agreement=round(exact.mean(), 3),
                   decoys=len(dec), decoys_rejected=round(dec.label.isin(["reverse", "unrelated"]).mean(), 3) if len(dec) else None)
        for kd in ("sim", "rand"):
            g = m[m.kind == kd]
            if len(g): row[f"{kd}_claimed_prereq_n{len(g)}"] = round(g.label.isin(["must", "helpful"]).mean(), 3)
        lo, hi = wilson(int(agree.sum()), len(real)); row["direction_agreement_95ci"] = f"{lo}-{hi}"
        for c, g in real.assign(agree=agree).groupby("confidence"):
            row[f"agree_{c}_n{len(g)}"] = round(g.agree.mean(), 3)
        rep.append(row)
    R = pd.DataFrame(rep)
    print(R.T.to_string(header=False))
    if len(per) >= 2:
        a, b = per[0], per[1]
        j = pd.concat([a, b], axis=1, join="inner").dropna()
        print("inter-labeller kappa (first two files):", round(kappa(j.iloc[:, 0].tolist(), j.iloc[:, 1].tolist()), 3))
    R.to_csv(f"{out_dir}/validation_report.csv", index=False)
    return R
