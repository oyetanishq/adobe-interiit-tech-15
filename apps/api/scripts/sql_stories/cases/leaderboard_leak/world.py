"""The Leaderboard Leak: the ML club's Monsoon Cup, where team T-117 jumped to first on the last day.

Planted (the same in both variants, so statements can name them):
- T-117 "Gradient Descent", created at exactly 2026-03-09 00:00:00 (the first second of the final week); members
  S-2041 Kabir Menon (the culprit), S-2042 Riya Desai (also submits), S-2043, S-2044, S-2045 (never submit).
- labels_private.csv is file F-07, owned by the organisers (ORG-1). Kabir opens it from a home IP and his team
  submits exactly 30 minutes later. Meera Iyer (S-1310) opens it twice from the Data Lab and submits within 30
  minutes; Rohan Ghosh (S-1422) opens it from home and submits 31 minutes later.
- On 14 March T-117 and T-205 tie on their best private score; on 15 March both jump. T-205 is honest: its
  public and private scores agree. T-117's private score is far above its public score.
- Decoys: a team created at 23:59:59 the day before the final week and one created on 15 March itself; NULL
  model types; submissions with no student_id (made with the team's API key); labels_public.csv, which many open;
  a team (T-133) with one submission whose private score beats its public by more than 0.15 although its best
  scores don't; a team (T-162) with a big gap on 12 March only; two teams tied higher up the 14 March board.

Variants differ in the number of teams, members and submissions, every noise value, and the exact times of the
planted events (statements never quote those).
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lib.world import Rng, Table  # noqa: E402

D = dt.datetime
START, LAST_DAY = D(2026, 3, 2), D(2026, 3, 15)
DAYS = [START + dt.timedelta(days=i) for i in range((LAST_DAY - START).days + 1)]
MODELS = ["xgboost", "lightgbm", "random_forest", "logistic", "resnet", "bert"]
TEAM_WORDS = [
    "Overfitters", "Null Hypothesis", "Batch Norms", "Learning Rate", "Dropout Club", "Kernel Panic", "Feature Store",
    "Loss Minimisers", "Random Seeds", "Tensor Flowers", "Bias Busters", "Early Stoppers", "Hidden Layer",
    "Data Wranglers", "Model Citizens", "Epoch Makers", "Gradient Boosters", "Confusion Matrix", "Vanishing Grads",
    "Attention Span", "Label Smoothers", "Cross Validators", "Outlier Squad", "Sigmoid Sisters", "Mean Squares",
    "Decision Stumps", "Silent Neurons", "Weight Decay", "Softmax Society", "Residual Crew", "Lasso Riders",
    "Ridge Walkers", "Bayes Bunch", "Markov Chainers", "PCA Pals", "Embedding Gang", "Pooling Party", "Stride Two",
    "Padding Same", "Patience Ten", "Seed 42", "Train Split", "Val Loss", "Top Five", "Beam Searchers", "Token Bucket",
    "Cosine Sims", "Leaky Relus", "Momentum", "Adam Optimisers", "Grid Searchers", "Bagging Boys", "Stacked Ensemble",
    "Tree Huggers", "K Nearest", "Naive Bayesians", "Shallow Learners", "Zero Shot", "Few Shot", "One Hot",
    "Normal Distribution", "Long Tail", "Precision Recall", "F1 Racers", "Area Under", "ROC Stars", "Slack Variables",
]
BRANCHES = ["CSE", "ECE", "EE", "ME", "MnC", "CH", "CE"]
LAB_PREFIXES = [("10.52.4", "ML Lab"), ("10.52.7", "Data Lab"), ("10.60.1", "Library")]
HOME_PREFIXES = ["49.36", "106.51", "157.48", "117.99"]

SUSPECT, SUSPECT_NAME = "S-2041", "Kabir Menon"
TEAM, TEAM_NAME = "T-117", "Gradient Descent"
T117_MEMBERS = [(SUSPECT, SUSPECT_NAME, "CSE", 3), ("S-2042", "Riya Desai", "MnC", 3), ("S-2043", "Neel Kapoor", "EE", 2),
                ("S-2044", "Trisha Rao", "CSE", 2), ("S-2045", "Parth Sen", "ME", 4)]
MEERA, ROHAN = ("S-1310", "Meera Iyer", "T-133"), ("S-1422", "Rohan Ghosh", "T-162")
PLANTED_NAMES = [m[1] for m in T117_MEMBERS] + [MEERA[1], ROHAN[1], "Hiya Joshi", "Charvi Nair", "Ira Kulkarni"]


def r3(x: float) -> float:
    return round(x, 3)


def build(variant: str) -> dict[str, Table]:
    rng = Rng(f"leaderboard-leak:{variant}")
    rng.reserve(*PLANTED_NAMES)
    hidden = variant == "hidden"
    n_teams = 64 if hidden else 48

    teams = Table(["team_id", "team_name", "created_at"])
    members = Table(["student_id", "team_id", "name", "branch", "year"])
    subs = Table(["sub_id", "team_id", "student_id", "submitted_at", "public_score", "private_score", "model_type"])
    files = Table(["file_id", "path", "owner_id", "kind"])
    log = Table(["log_id", "student_id", "file_id", "accessed_at", "ip"])
    labs = Table(["ip_prefix", "lab_name"])
    for p, n in LAB_PREFIXES:
        labs.add(p, n)

    # ---------------------------------------------------------------- teams and members
    planted_teams = {TEAM: (TEAM_NAME, D(2026, 3, 9, 0, 0, 0)), "T-205": ("Vanishing Grads", D(2026, 2, 20, 11, 5)),
                     "T-133": ("Kernel Panic", D(2026, 2, 12, 9, 30)), "T-162": ("Batch Norms", D(2026, 2, 18, 16, 45)),
                     "T-150": ("Seed 42", D(2026, 3, 8, 23, 59, 59)), "T-301": ("Zero Shot", D(2026, 3, 15, 18, 20))}
    names = [w for w in TEAM_WORDS if w not in {v[0] for v in planted_teams.values()}]
    rng.shuffle(names)
    ids = rng.sample([i for i in range(100, 400) if f"T-{i}" not in planted_teams], n_teams - len(planted_teams))
    team_rows: dict[str, tuple[str, D]] = dict(planted_teams)
    for i, tid in enumerate(sorted(ids)):
        created = rng.moment(D(2026, 2, 1), D(2026, 3, 14, 20)) if rng.random() < 0.85 else rng.moment(D(2026, 3, 9, 0, 0, 1), D(2026, 3, 14, 20))
        team_rows[f"T-{tid}"] = (names[i % len(names)] + ("" if i < len(names) else f" {i}"), created)
    for tid in sorted(team_rows):
        teams.add(tid, team_rows[tid][0], team_rows[tid][1])

    student_ids = iter(rng.sample(range(1000, 1999), 900))
    roster: dict[str, list[str]] = {}
    for tid in sorted(team_rows):
        if tid == TEAM:
            ppl = [list(m) for m in T117_MEMBERS] + ([["S-2046", "Hiya Joshi", "CH", 1]] if hidden else [])
        else:
            ppl = []
            for _ in range(rng.randint(2, 5)):
                sid = f"S-{next(student_ids)}"
                while sid in (MEERA[0], ROHAN[0], "S-1555", "S-1777"):
                    sid = f"S-{next(student_ids)}"
                ppl.append([sid, rng.name(), rng.choice(BRANCHES), rng.randint(1, 4)])
            if tid == MEERA[2]:
                ppl[0][:2] = [MEERA[0], MEERA[1]]
            if tid == ROHAN[2]:
                ppl[0][:2] = [ROHAN[0], ROHAN[1]]
            if hidden and tid == "T-205":
                ppl[0][:2] = ["S-1555", "Charvi Nair"]
            if tid == "T-150":
                ppl[0][:2] = ["S-1777", "Ira Kulkarni"]
        roster[tid] = [p[0] for p in ppl]
        for sid, name, branch, year in ppl:
            members.add(sid, tid, name, branch, year)

    # ---------------------------------------------------------------- submissions
    # Each team has a skill; its best private score on a day is skill ± 0.004, so the daily board is stable and
    # only the planted teams jump. Each submission's public score is within 0.02 of its private score.
    sub_rows: list[list] = []
    skills = {tid: rng.uniform(0.55, 0.88) for tid in team_rows}
    skills.update({TEAM: 0.70, "T-205": 0.70, "T-133": 0.62, "T-162": 0.66})
    tied_high = sorted((t for t in team_rows if t not in planted_teams and 0.80 < skills[t] < 0.86), key=lambda t: skills[t])[:2]

    def day_subs(tid: str, day: D, best: float, gap: float = 0.0, count: int | None = None) -> None:
        k = count or rng.randint(1, 4)
        created = team_rows[tid][1]
        lo = max(day + dt.timedelta(hours=7), created + dt.timedelta(minutes=5))
        hi = day + dt.timedelta(hours=23, minutes=50)
        if lo >= hi:
            return
        for j in range(k):
            private = best if j == 0 else r3(best - rng.uniform(0.004, 0.06))
            public = r3(private - gap if j == 0 and gap else private + rng.uniform(-0.02, 0.02))
            pool = [SUSPECT, "S-2042"] if tid == TEAM else roster[tid]  # T-117's other members never submit
            who = rng.choice(pool) if rng.random() > 0.12 else None
            model = rng.choice(MODELS) if rng.random() > 0.07 else None
            sub_rows.append([tid, who, rng.moment(lo, hi), public, private, model])

    for day in DAYS:
        for tid in sorted(team_rows):
            if tid in (TEAM, "T-205") and day >= D(2026, 3, 14):
                continue
            if tid == TEAM and rng.random() < 0.3:
                continue
            if tid != TEAM and tid != "T-205" and rng.random() > 0.8 and day < D(2026, 3, 14):
                continue
            best = r3(skills[tid] + rng.uniform(-0.004, 0.004))
            if day == D(2026, 3, 14):
                if tid in tied_high:
                    best = 0.811
                while best in (0.712, 0.811) and tid not in tied_high:
                    best = r3(best + 0.001)
            if tid == "T-162" and day == D(2026, 3, 12):
                day_subs(tid, day, r3(skills[tid] + 0.002), gap=0.21, count=1)
                continue
            day_subs(tid, day, best)

    # planted: the tie on 14 March, the jump on 15 March, T-133's one odd submission
    j = 0.002 if hidden else 0.0
    sub_rows.append([TEAM, "S-2042", D(2026, 3, 14, 15, 2), 0.705, 0.712, "lightgbm"])
    sub_rows.append([TEAM, SUSPECT, D(2026, 3, 14, 21, 40), 0.69, 0.684, "lightgbm"])
    sub_rows.append(["T-205", roster["T-205"][0], D(2026, 3, 14, 11, 15), 0.717, 0.712, "xgboost"])
    sub_rows.append(["T-205", roster["T-205"][1], D(2026, 3, 15, 16, 40), r3(0.897 + j), r3(0.905 + j), "xgboost"])
    sub_rows.append(["T-205", roster["T-205"][0], D(2026, 3, 15, 10, 5), 0.861, 0.858, "lightgbm"])
    # T-133: one upload's private score is 0.17 above its public one, but the team's best public score that day
    # (0.64) is above its best private score, so only a per-row WHERE flags it. Its scores stay near its skill,
    # so it doesn't move on the daily board (case file 7).
    sub_rows.append(["T-133", MEERA[0], D(2026, 3, 15, 13, 10), 0.45, 0.62, None])
    sub_rows.append(["T-133", roster["T-133"][-1], D(2026, 3, 15, 9, 0), 0.64, 0.601, "logistic"])

    # the labels file events (exact times differ by variant; statements never quote them)
    shift = dt.timedelta(minutes=23 if hidden else 0)
    kabir_open = D(2026, 3, 15, 1, 12, 37) + shift
    sub_rows.append([TEAM, SUSPECT, kabir_open + dt.timedelta(minutes=30), r3(0.802 + j), r3(0.991 - j), "lightgbm"])
    sub_rows.append([TEAM, "S-2042", kabir_open + dt.timedelta(hours=9), 0.79, 0.962, "lightgbm"])
    meera_open = D(2026, 3, 13, 15, 4, 10) + shift
    sub_rows.append(["T-133", MEERA[0], meera_open + dt.timedelta(minutes=12), 0.615, 0.62, "random_forest"])
    rohan_open = D(2026, 3, 14, 22, 30, 0) + shift
    sub_rows.append(["T-162", ROHAN[0], rohan_open + dt.timedelta(minutes=31), 0.66, 0.657, "xgboost"])

    sub_rows.sort(key=lambda r: r[2])
    for i, r in enumerate(sub_rows, start=5001):
        subs.add(i, *r)

    # ---------------------------------------------------------------- files and the access log
    file_rows = [("F-01", "train.csv", "ORG-1", "data"), ("F-02", "test_public.csv", "ORG-1", "data"),
                 ("F-03", "labels_public.csv", "ORG-1", "data"), ("F-04", "sample_submission.csv", "ORG-1", "template"),
                 ("F-05", "leaderboard_snapshot.csv", "ORG-1", "report"), ("F-06", "rules.pdf", "ORG-1", "doc"),
                 ("F-07", "labels_private.csv", "ORG-1", "restricted"), ("F-08", "scoring.py", "ORG-1", "code")]
    uploaders = rng.sample([s for t in sorted(roster) for s in roster[t] if t != TEAM], 14)
    for k, sid in enumerate(uploaders + [SUSPECT], start=9):
        file_rows.append((f"F-{k:02d}", f"notebooks/{sid.lower()}_baseline_{k}.ipynb", sid, "notebook"))
    for f in file_rows:
        files.add(*f)
    public_files = ["F-01", "F-02", "F-03", "F-04", "F-05", "F-06", "F-08"]
    weights = [5, 4, 3, 2, 4, 1, 1]

    def ip_for(sid: str) -> str:
        if rng.random() < 0.55:
            return rng.ip(rng.choice(LAB_PREFIXES)[0])
        return f"{rng.choice(HOME_PREFIXES)}.{rng.randint(1, 250)}.{rng.randint(2, 250)}"

    events: list[list] = []
    everyone = [s for t in sorted(roster) for s in roster[t]]
    for _ in range(3100 if hidden else 2300):
        sid = rng.choice(everyone)
        events.append([sid, rng.choices(public_files, weights)[0], rng.moment(D(2026, 3, 1, 8), D(2026, 3, 15, 23, 50)), ip_for(sid)])
    for _ in range(40):  # the organisers check the private labels themselves; they're not competitors
        events.append(["ORG-1", "F-07", rng.moment(D(2026, 3, 1, 8), D(2026, 3, 15, 23)), "10.1.0.5"])

    home = "49.36.118.7"
    # Kabir: looks at the leaderboard, opens the private labels 95 s later from home; someone else's access
    # lands in between, so a LAG without PARTITION BY picks the wrong previous row
    events.append([SUSPECT, "F-05", kabir_open - dt.timedelta(seconds=95), home])
    events.append([rng.choice(roster["T-205"]), "F-01", kabir_open - dt.timedelta(seconds=40), "10.52.4.31"])
    events.append([SUSPECT, "F-07", kabir_open, home])
    # Meera opens it twice from the Data Lab (her TA account); Rohan once, from home
    events.append([MEERA[0], "F-02", meera_open - dt.timedelta(minutes=7, seconds=12), "10.52.7.44"])
    events.append([MEERA[0], "F-07", meera_open, "10.52.7.44"])
    events.append([MEERA[0], "F-07", meera_open + dt.timedelta(minutes=3, seconds=5), "10.52.7.44"])
    events.append([ROHAN[0], "F-03", rohan_open - dt.timedelta(minutes=18), "157.48.20.9"])
    events.append([ROHAN[0], "F-07", rohan_open, "157.48.20.9"])
    if hidden:  # one more competitor opens it from the library and never submits after
        events.append(["S-1555", "F-06", D(2026, 3, 12, 10, 1, 0), "10.60.1.12"])
        events.append(["S-1555", "F-07", D(2026, 3, 12, 10, 6, 40), "10.60.1.12"])
    # Ira (T-150) uploads a notebook and checks it; the notebook belongs to her, not to the labels
    events.sort(key=lambda e: e[2])
    # logs come from two servers, so ids are not in time order
    log_ids = rng.sample(range(10_000, 99_999), len(events))
    for lid, e in zip(log_ids, events):
        log.add(lid, *e)
    log.rows.sort(key=lambda r: r[0])

    return {"teams": teams, "members": members, "submissions": subs, "files": files, "access_log": log, "lab_ips": labs}
