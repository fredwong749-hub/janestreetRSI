# Exact Bailey et al. (2014) E[max_N] (R-Papers-014); N_max = largest N with E[max_N] <= SR*sqrt(T). Output: T -> {SR: N_max}.
from statistics import NormalDist
import math
Z=NormalDist().inv_cdf; g=0.5772156649
def emax(N): return (1-g)*Z(1-1/N)+g*Z(1-1/(N*math.e))
def nmax(T,SR):
    tgt=SR*math.sqrt(T); N=2
    while emax(N+1)<=tgt: N+=1
    return N
for T in (17.5,15.1,12.25,12.1,8.0,5.5,3.0):
    print(T, {SR:nmax(T,SR) for SR in (0.5,0.8,1.0)})
