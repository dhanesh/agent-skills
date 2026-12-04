"""Plateau rule: P(a pass reads 'no measurable gain' vs previous) and P(two in a row), graded score,
sequential zb=1.9, futility z<0, 'no gain' = test does not cross AND point estimate < +0.05 share."""
import random
from stoprule_sim2 import *
def nogain(d,e,sims=1500,seed=11,zb=1.9,fut=0.0,pe_max=0.05):
    rng=random.Random(seed); ng=0
    for _ in range(sims):
        vcs=[[rng.gauss(0,0.5) for _ in range(K)] for _ in REPS]
        a=[[] for _ in REPS]; b=[[] for _ in REPS]; crossed=False
        for look in range(3):
            for i,(r,vc) in enumerate(zip(REPS,vcs)):
                a[i]+=[run(rng,d,0,vc)[0] for _ in range(r)]; b[i]+=[run(rng,d,e,vc)[0] for _ in range(r)]
            diff,z=zstat(a,b)
            if z>=zb: crossed=True; break
            if z<fut: break
        ng+= (not crossed) and diff<pe_max
    return ng/sims
rng=random.Random(1); d=calib_d(rng)
for pe in (0.05,0.03):
    print(f"pe_max={pe}")
    for g in (0,0.05,0.10,0.20):
        e=calib_e(rng,d,g) if g else 0.0; p=nogain(d,e,pe_max=pe)
        print(f"  true +{int(g*100):<2} binary-equiv: P(no gain, one pass)={p:.2f}  P(two in a row)={p*p:.2f}")
