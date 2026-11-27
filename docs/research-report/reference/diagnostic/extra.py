
import sys, json, numpy as np
import diag_sim as D
n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
seed = 20261112
w = np.ones(D.N)
bank = D.build_bank(np.random.default_rng(seed + 1), D.LAYOUT_MIXED)
est = D.Estimator(D.EDGES_EST)
est_soft9 = D.Estimator([(u, v, 0.90) for u, v in D.WITHIN_EDGES])
D.REF["est"] = est
def go(*a, **k):
    r, _ = D.experiment(*a, **k)
    print(json.dumps(r), flush=True)
OVER = dict(mu=-0.5, sd=0.5, overclaim=2.0)
GUESS = dict(idk=0.0)
UNDER = dict(idk=0.6, u1=0.25)
SELF15 = {1: 0.4, 2: 0.7, 3: 1.0, 4: 1.25, 5: 1.5}
base = dict(hi=0.85)
go("base_hi0.85", n, seed, est, bank, w, cfg=base)
go("base_hi0.85_soft0.9", n, seed, est_soft9, bank, w, cfg=base)
go("selfcred", n, seed, est, bank, w, cfg=dict(base, selfcred=True))
go("idk_adapt", n, seed, est, bank, w, cfg=dict(base, idk_adapt=True))
go("selfcred+idk_adapt", n, seed, est, bank, w, cfg=dict(base, selfcred=True, idk_adapt=True))
go("selfLRcap1.5", n, seed, est, bank, w, cfg=dict(base, self_lr=SELF15))
go("ALL(selfcred+idk_adapt+cap1.5)", n, seed, est, bank, w, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
go("ALL_soft0.9", n, seed, est_soft9, bank, w, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
go("weak_idk_LR0.2", n, seed, est, bank, w, idk="weakidk", cfg=base)
m = max(400, n // 3)
for nm, per in (("overclaimer", OVER), ("guesser", GUESS), ("underconfident_master", UNDER)):
    go(f"{nm}|base_hi0.85", m, seed + 5, est, bank, w, persona=per, cfg=base)
    go(f"{nm}|selfcred", m, seed + 5, est, bank, w, persona=per, cfg=dict(base, selfcred=True))
    go(f"{nm}|idk_adapt", m, seed + 5, est, bank, w, persona=per, cfg=dict(base, idk_adapt=True))
    go(f"{nm}|ALL", m, seed + 5, est, bank, w, persona=per, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
    go(f"{nm}|weak_idk_LR0.2", m, seed + 5, est, bank, w, persona=per, idk="weakidk", cfg=base)
for nm, per in (("beginner", dict(mu=-1.2, sd=0.4, progress=dict(A=1, B=1, C=0, D=0))),
                ("intermediate", dict(mu=0.0, sd=0.4, progress=dict(A=3, B=2, C=1, D=2))),
                ("strong", dict(mu=1.3, sd=0.4, progress=dict(A=5, B=4, C=3, D=4)))):
    go(f"{nm}|ALL", m, seed + 5, est, bank, w, persona=per, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
    go(f"{nm}|ALL_nmax18_t17", m, seed + 5, est, bank, w, persona=per, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15, n_max=18, t_soft=17*60.0))
rt = D.retest(max(400, n // 2), seed + 9, est, bank, w, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
print("RETEST_ALL", json.dumps(rt), flush=True)
a, _ = D.experiment("det", 60, seed, est, bank, w, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
b, _ = D.experiment("det", 60, seed, est, bank, w, cfg=dict(base, selfcred=True, idk_adapt=True, self_lr=SELF15))
print("DETERMINISTIC_ALL", json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True), flush=True)
