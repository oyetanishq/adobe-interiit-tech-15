"""Stronger static baseline: a data-optimised fixed form (greedy forward selection that minimises the
mean Brier score on 400 TRAINING students, common random numbers), evaluated on the 2000 TEST students
and compared with the adaptive procedure at equal length."""
import sys, json, math, numpy as np
import diag_sim as D

n_test = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
seed = 20261112
w = np.ones(D.N)
bank = D.build_bank(np.random.default_rng(seed + 1), D.LAYOUT_MIXED)
est = D.Estimator(D.EDGES_EST)
D.REF["est"] = est

# ---- training sample (different seed from the test students) ----
rng_tr = np.random.default_rng(777)
train = []
for k in range(400):
    stu = D.gen_student(rng_tr)
    rr = np.random.default_rng([777, k])
    resp = [D.respond(rr, stu, it, True) for it in bank]          # one fixed response per item (CRN)
    pi, ll = D.priors_for(stu, True)
    sess = D.Session(est, pi, ll)
    truth = np.array([stu["true"][s] for s in D.SKILLS], float)
    train.append((sess, resp, truth))

liks = [D.item_liks(it, True) for it in bank]
comp_idx = [est.comps.index(est.comp_of[it["skill"]]) for it in bank]

def brier_after(sess, j, r, truth):
    c = est.comps[comp_idx[j]]
    k = comp_idx[j]
    b = c.B[:, c.loc[bank[j]["skill"]]]
    lp = sess.logp[k] + b * math.log(liks[j][0][r]) + (1 - b) * math.log(liks[j][1][r])
    p = np.exp(lp - lp.max()); p /= p.sum()
    m = sess.marginals()
    m[[D.IDX[s] for s in c.skills]] = p @ c.B
    return float(((m - truth) ** 2).mean())

form = []
for step in range(20):
    best, bestj = 1e9, None
    for j in range(len(bank)):
        if j in form:
            continue
        sc = np.mean([brier_after(s, j, resp[j], t) for s, resp, t in train])
        if sc < best:
            best, bestj = sc, j
    form.append(bestj)
    for s, resp, t in train:
        l1, l0 = liks[bestj]
        s.update(bank[bestj]["skill"], float(l1[resp[bestj]]), float(l0[resp[bestj]]))
    print("step", step + 1, bank[bestj]["id"], bank[bestj]["tier"], bank[bestj]["fmt"], round(best, 4), flush=True)

def go(*a, **k):
    r, _ = D.experiment(*a, **k)
    print(json.dumps(r), flush=True)

for L in (6, 8, 10, 12, 14, 20):
    go(f"fixed_OPT_{L}", n_test, seed, est, bank, w, policy="fixed", fixed_items=form[:L], cfg=dict(n_max=L))
