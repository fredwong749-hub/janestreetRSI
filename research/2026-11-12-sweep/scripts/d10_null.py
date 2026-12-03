"""D10 top-5 share under a Gaussian null, by activity level. Pure arithmetic, no data.
Book: n active days over Y years, daily mean mu = SR_active * sigma / sqrt(n/Y) ... we parametrise by annual SR of the
ACTIVE-day series (SR_ann = mu/sigma * sqrt(n_per_year)). top5 share = sum of 5 largest daily PnL / total PnL."""
import numpy as np
rng = np.random.default_rng(7)
Y = 15
print("n/yr  SR_ann   P(top5<=25%)   median top5   P(total>0)   SR needed for median<=25% (approx)")
for npy in (4, 8, 12, 16, 24, 48, 125, 252):
    n = npy * Y
    row = []
    for sr in (0.5, 0.773, 0.84, 1.0, 1.5, 2.0):
        mu = sr / np.sqrt(npy)  # sigma = 1
        x = rng.standard_normal((20000, n)) + mu
        tot = x.sum(1)
        top5 = np.sort(x, axis=1)[:, -5:].sum(1)
        share = np.where(tot > 0, top5 / np.where(tot > 0, tot, 1), np.inf)
        row.append((sr, (share <= 0.25).mean(), np.median(share[np.isfinite(share)]), (tot > 0).mean()))
    # find SR where median share = 25%
    need = None
    for sr in np.arange(0.2, 4.01, 0.05):
        mu = sr / np.sqrt(npy)
        x = rng.standard_normal((4000, n)) + mu
        tot = x.sum(1); top5 = np.sort(x, axis=1)[:, -5:].sum(1)
        ok = tot > 0
        med = np.median(top5[ok] / tot[ok]) if ok.sum() > 100 else np.inf
        if med <= 0.25:
            need = sr; break
    for sr, p, med, pp in row:
        print(f"{npy:4d}  {sr:5.2f}   {p:6.2f}         {med:6.2f}       {pp:5.2f}      {need}")
    print()
