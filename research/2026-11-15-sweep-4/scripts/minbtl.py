# Exact Bailey et al. (2014) E[max_N] (R-Papers-014); N_max = largest N with E[max_N] <= SR*sqrt(T). Output: T -> {SR: N_max}.
# sweep-4: same method as research/2026-11-13-sweep-3/scripts/minbtl.py, T list changed to the owned EOD option windows
# (14.0 = 2010-01..2023-12 OptionsDX; 13.0 = 2011-01..2023-12 liquid SPXW Fridays; 10.6 = 2013-05..2023-12 VX-hedged; 8.0 = 2016-2023 MWF SPXW; 7.0 = 2017-23; 5.5 = old 2020-25)
from statistics import NormalDist
import math
Z=NormalDist().inv_cdf; g=0.5772156649
def emax(N): return (1-g)*Z(1-1/N)+g*Z(1-1/(N*math.e))
def nmax(T,SR):
    tgt=SR*math.sqrt(T); N=2
    while emax(N+1)<=tgt: N+=1
    return N
for T in (14.0,13.0,10.6,8.0,7.0,5.5):
    print(T, {SR:nmax(T,SR) for SR in (0.5,0.8,1.0)})
