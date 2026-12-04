"""Draft-2 stop-rule simulation. Stdlib only, model-free.
Latent model: run r of task t in arm a passes check c with p = sigmoid(d_t + e_a + u_r + v_c),
u_r ~ N(0, s_run) (shared by all checks in a run, so checks are correlated), v_c ~ N(0, 0.5).
Binary success = all K checks pass. Graded score = share of checks passed.
The arm effect e is calibrated so that binary success rises by `gain` points from base 0.50.
Statistic: task-stratified mean difference, one-sided z on stratified variance."""
import math, random, statistics as st
REPS=[5,3,3,3,3,3]; K=5; S_RUN=1.2
def sig(x): return 1/(1+math.exp(-x))
def run(rng,d,e,vc):
    u=rng.gauss(0,S_RUN); p=[rng.random()<sig(d+e+u+v) for v in vc]; return sum(p)/K, int(all(p))
def calib_d(rng,target=0.5,n=4000):
    lo,hi=-2,8
    for _ in range(30):
        mid=(lo+hi)/2; vc=[0]*K
        s=sum(run(rng,mid,0,vc)[1] for _ in range(n))/n
        lo,hi=(mid,hi) if s<target else (lo,mid)
    return (lo+hi)/2
def calib_e(rng,d,gain,n=4000):
    lo,hi=0,6
    for _ in range(30):
        mid=(lo+hi)/2; s=sum(run(rng,d,mid,[0]*K)[1] for _ in range(n))/n
        lo,hi=(mid,hi) if s<0.5+gain else (lo,mid)
    return (lo+hi)/2
def zstat(a,b):
    # a,b: per task lists of values; stratified difference weighted by REPS share
    w=[r/sum(REPS) for r in REPS]; diff=0; var=0
    for wi,xa,xb in zip(w,a,b):
        diff+=wi*(st.mean(xb)-st.mean(xa))
        va=st.pvariance(xa)+1e-4; vb=st.pvariance(xb)+1e-4
        var+=wi*wi*(va/len(xa)+vb/len(xb))
    return diff, diff/math.sqrt(var)
def one(rng,d,e_base,e_cand,mult,graded):
    vcs=[[rng.gauss(0,0.5) for _ in range(K)] for _ in REPS]
    idx=0 if graded else 1
    a=[[run(rng,d,e_base,vc)[idx] for _ in range(r*mult)] for r,vc in zip(REPS,vcs)]
    b=[[run(rng,d,e_cand,vc)[idx] for _ in range(r*mult)] for r,vc in zip(REPS,vcs)]
    return a,b
def fixed(d,e,graded,mult=1,alpha_z=1.2816,sims=1500,seed=3):
    rng=random.Random(seed); hit=0
    for _ in range(sims):
        a,b=one(rng,d,0,e,mult,graded); _,z=zstat(a,b); hit+=z>=alpha_z
    return hit/sims
def sequential(d,e,graded,sims=1500,seed=5,zb=1.6449,fut=0.0):
    """Up to 3 looks at 20/40/60 runs per arm (Pocock-like z=1.645 at each look gives about 0.10
    overall one-sided). Stop early for futility when z < fut. Returns P(pass), mean runs per arm."""
    rng=random.Random(seed); hit=0; used=0
    for _ in range(sims):
        vcs=[[rng.gauss(0,0.5) for _ in range(K)] for _ in REPS]; idx=0 if graded else 1
        a=[[] for _ in REPS]; b=[[] for _ in REPS]
        for look in range(3):
            for i,(r,vc) in enumerate(zip(REPS,vcs)):
                a[i]+= [run(rng,d,0,vc)[idx] for _ in range(r)]
                b[i]+= [run(rng,d,e,vc)[idx] for _ in range(r)]
            _,z=zstat(a,b)
            if z>=zb: hit+=1; break
            if z<fut: break
        used+=len(a[0])//REPS[0]*20
    return hit/sims, used/sims
if __name__=="__main__":
    rng=random.Random(1); d=calib_d(rng)
    print(f"calibrated d={d:.2f} (binary success 0.50 at baseline), K={K} checks, run sd={S_RUN}")
    print("gain | fixed20 binary | fixed20 graded | fixed40 graded | seq<=60 binary (P, runs) | seq<=60 graded (P, runs)")
    for g in (0.0,0.10,0.20,0.30):
        e=calib_e(rng,d,g) if g else 0.0
        fb=fixed(d,e,False); fg=fixed(d,e,True); fg2=fixed(d,e,True,mult=2)
        sb=sequential(d,e,False); sg=sequential(d,e,True)
        print(f"+{int(g*100):<3} | {fb:.2f} | {fg:.2f} | {fg2:.2f} | {sb[0]:.2f} {sb[1]:.0f} | {sg[0]:.2f} {sg[1]:.0f}")
