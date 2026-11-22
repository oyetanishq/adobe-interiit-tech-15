import itertools, random
F = {"programme":3,"goal":5,"tier":3,"entry_sem":3,"time_budget":3,"engagement":5,"self_report":3,"compliance":3,"goal_dyn":3}
names=list(F); n=len(names)
full=1
for v in F.values(): full*=v
def all_pairs():
    s=set()
    for i,j in itertools.combinations(range(n),2):
        for a in range(F[names[i]]):
            for b in range(F[names[j]]):
                s.add((i,a,j,b))
    return s
def pairs_of(row):
    return {(i,row[i],j,row[j]) for i,j in itertools.combinations(range(n),2)}
def greedy(seed, fixed_rows=None, cand=400):
    rnd=random.Random(seed); unc=all_pairs(); rows=[]
    if fixed_rows:
        for core in fixed_rows:
            best=None;bg=-1
            for _ in range(cand):
                r=list(core)+[rnd.randrange(F[names[k]]) for k in range(len(core),n)]
                g=len(pairs_of(r)&unc)
                if g>bg: bg=g;best=r
            rows.append(best); unc-=pairs_of(best)
    while unc:
        best=None;bg=-1
        for _ in range(cand):
            r=[rnd.randrange(F[names[k]]) for k in range(n)]
            g=len(pairs_of(r)&unc)
            if g>bg: bg=g;best=r
        rows.append(best); unc-=pairs_of(best)
    return rows
print("full factorial:",full,"total pairs:",len(all_pairs()))
print("pure pairwise rows (5 seeds):",[len(greedy(s)) for s in range(5)])
core=list(itertools.product(range(3),range(5),range(3)))
res=[len(greedy(s,core)) for s in range(5)]
print("45-cell core grid + pairwise completion rows (5 seeds):",res)
# 3-way coverage achieved by 93-row dev grid (45 core + 48 deep replicates random) -- measure 3-way coverage of the 45-row design
rows=greedy(0,core)
tot=0;cov=set()
for i,j,k in itertools.combinations(range(n),3):
    tot+=F[names[i]]*F[names[j]]*F[names[k]]
for r in rows:
    for i,j,k in itertools.combinations(range(n),3):
        cov.add((i,r[i],j,r[j],k,r[k]))
print("3-way coverage of %d-row design: %.1f%% of %d triples"%(len(rows),100*len(cov)/tot,tot))
