"""Draft-2 rule with a stratified permutation test at each look (primary = outcome share O).
Mixed task difficulty: d_t = d0 + N(0, 1) per simulated benchmark. d0 calibrated so mean
baseline binary success = base. Cross when one-sided permutation p <= PB; futility when diff < 0."""
import math, random
from stoprule_sim2 import REPS, K, S_RUN, sig, run
PB=0.03; NPERM=200
def perm(a,b,rng):
    w=[r/sum(REPS) for r in REPS]
    def stat(a,b): return sum(wi*(sum(xb)/len(xb)-sum(xa)/len(xa)) for wi,xa,xb in zip(w,a,b))
    obs=stat(a,b); ge=0
    for _ in range(NPERM):
        aa=[];bb=[]
        for xa,xb in zip(a,b):
            pool=xa+xb; rng.shuffle(pool); aa.append(pool[:len(xa)]); bb.append(pool[len(xa):])
        ge+= stat(aa,bb)>=obs-1e-12
    return obs,(ge+1)/(NPERM+1)
def bench(rng,d0):
    return [d0+rng.gauss(0,1) for _ in REPS],[[rng.gauss(0,0.5) for _ in range(K)] for _ in REPS]
def base_rate(d0,n=3000,seed=2):
    rng=random.Random(seed); s=0
    for _ in range(n):
        ds,vcs=bench(rng,d0); i=rng.randrange(len(REPS)); s+=run(rng,ds[i],0,vcs[i])[1]
    return s/n
def calib(target,lo=-6,hi=10):
    for _ in range(22):
        mid=(lo+hi)/2; lo,hi=(mid,hi) if base_rate(mid)<target else (lo,mid)
    return (lo+hi)/2
def calib_e(d0,gain,n=3000):
    b=base_rate(d0,n); lo,hi=0,6
    for _ in range(22):
        mid=(lo+hi)/2; rng=random.Random(4); s=0
        for _ in range(n):
            ds,vcs=bench(rng,d0); i=rng.randrange(len(REPS)); s+=run(rng,ds[i],mid,vcs[i])[1]
        lo,hi=(mid,hi) if s/n<b+gain else (lo,mid)
    return (lo+hi)/2
def seq(d0,e,sims=600,seed=9):
    rng=random.Random(seed); hit=0; used=0
    for _ in range(sims):
        ds,vcs=bench(rng,d0); a=[[] for _ in REPS]; b=[[] for _ in REPS]
        for look in range(3):
            for i,(r,d,vc) in enumerate(zip(REPS,ds,vcs)):
                a[i]+=[run(rng,d,0,vc)[0] for _ in range(r)]; b[i]+=[run(rng,d,e,vc)[0] for _ in range(r)]
            diff,p=perm(a,b,rng)
            if p<=PB: hit+=1; break
            if diff<0: break
        used+=len(a[0])//REPS[0]*20
    return hit/sims, used/sims
if __name__=="__main__":
    print(f"permutation per look, cross p<={PB}, futility diff<0, {NPERM} shuffles, mixed task difficulty sd 1")
    for base in (0.2,0.5,0.85):
        d0=calib(base); row=[f"base {base:.2f}:"]
        for g in ((0,0.1,0.2) if base<0.8 else (0,0.1)):
            e=calib_e(d0,g) if g else 0.0; p,r=seq(d0,e); row.append(f"+{int(g*100)} P={p:.2f} runs={r:.0f}")
        print("  ".join(row), flush=True)
