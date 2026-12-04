"""Simulate the drafted first-run benchmark stop rule (criterion a: success >= +20 points, one-sided
stratified permutation p <= 0.10). Stdlib only. Tasks: T1 x5, T2-T6 x3 = 20 runs per arm."""
import random, sys
REPS=[5,3,3,3,3,3]
def perm_p(a,b,rng,n=400):
    # a,b: lists per task of 0/1 outcomes; statistic = mean(b)-mean(a); shuffle labels within task
    obs=sum(map(sum,b))-sum(map(sum,a))
    ge=0
    for _ in range(n):
        s=0
        for xa,xb in zip(a,b):
            pool=xa+xb; rng.shuffle(pool); s+=sum(pool[len(xa):])-sum(pool[:len(xa)])
        ge+= s>=obs
    return (ge+1)/(n+1)
def sim(base_p, delta, pooled_base_passes=1, sims=300, seed=7):
    rng=random.Random(seed); hit_sig=0; hit_rule=0
    for _ in range(sims):
        a=[[int(rng.random()<base_p) for _ in range(r*pooled_base_passes)] for r in REPS]
        b=[[int(rng.random()<base_p+delta) for _ in range(r)] for r in REPS]
        ma=sum(map(sum,a))/sum(map(len,a)); mb=sum(map(sum,b))/sum(map(len,b))
        p=perm_p(a,b,rng)
        hit_sig+= p<=0.10
        hit_rule+= (p<=0.10 and mb-ma>=0.20)
    return hit_sig/sims, hit_rule/sims
print("base_p delta pooled  P(p<=.10)  P(rule a: p<=.10 AND observed gain>=20pt)")
for pooled in (1,3):
    for d in (0.0,0.10,0.20,0.30):
        s,r=sim(0.5,d,pooled)
        print(f"0.50  +{int(d*100):<3}  x{pooled}     {s:.2f}       {r:.2f}")
