"""Lead pilot between debates 1 and 2 (Store.as_of only, no engine): does (log rolling log-HAR forecast of next-session SPX RTH RV - log bias-adjusted VIX^2/252) predict next-day VX front-month moves? Run: uv run python docs/knowledge/F1/scripts/f1_pilot_vx_signal.py > docs/knowledge/F1/scripts/f1_pilot_vx_signal_out.md
next-day VX front-month moves? Decides whether the second F1 debate is worth holding on a VX mapping."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[4]))
from src.data.store import Store
from src.data.futures_calendar import continuous_series
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import f1_000001_falsify as F

store = Store('/home/fredw/quant/quant-vol-rsi/data/canonical')
bars = F.load_spx_rth(store); ret = F.intraday_returns(bars); d = F.daily_rv(ret, bars)
rv = d['rv']  # RTH intraday RV of session d (known at 16:01 ET of d)
# also total variance incl. overnight: rv + r2_overnight(d)  -> target choice: next session's RTH RV
X = pd.DataFrame({'d': rv, 'w': rv.rolling(5).mean(), 'm': rv.rolling(22).mean()})
y = rv.shift(-1)
fc = F.ols_forecast(y, X, 'rolling', log=True)            # rolling 1000, log, forecast of RV_{d+1} made at close of d
vix = F.load_vix(store)
vix_d = ((vix / 100.0) ** 2 / 252.0).reindex(rv.index)     # VIX close of d (visible 16:30 ET of d)
vix_adj = vix_d * (rv / vix_d).expanding(min_periods=250).mean()   # causal level correction (RTH RV vs 30d implied)
z = np.log(fc) - np.log(vix_adj)
# VX front month (Cboe per-contract, 2013+), unadjusted
vx = continuous_series('VX', 0, 'unadjusted', as_of=F.CUTOFF, store=store)
vx['date'] = pd.to_datetime(vx['event_time']).dt.tz_localize(None).dt.normalize()
vx = vx.set_index('date')
# Cboe daily open: fetch directly
raw = store.as_of(F.CUTOFF, None, ['open', 'settle', 'close'], table='futures_daily')
raw = raw[raw['source'].str.startswith('cboe')]
raw['date'] = pd.to_datetime(raw['event_time']).dt.tz_localize(None).dt.normalize()
op = raw.set_index(['date', 'instrument_id'])['open']
vx['open'] = [op.get((dt, cid), np.nan) for dt, cid in zip(vx.index, vx['contract_id'])]
vx = vx[['contract_id', 'open', 'settle']]
df = pd.DataFrame({'z': z, 'fc': fc, 'vix_adj': vix_adj}).join(vx, how='inner').dropna(subset=['z', 'settle'])
nxt = df.shift(-1); nxt2 = df.shift(-2)
same1 = (df['contract_id'] == nxt['contract_id'])
# returns in index points (per contract $1000/pt); only within the same contract (skip roll days)
df['r_ss'] = np.where(same1, nxt['settle'] - df['settle'], np.nan)                 # settle d -> settle d+1 (info only)
df['r_os'] = np.where(same1, nxt['settle'] - nxt['open'], np.nan)                  # open d+1 -> settle d+1 (tradable)
same2 = (nxt['contract_id'] == nxt2['contract_id'])
df['r_oo'] = np.where(same1 & same2, nxt2['open'] - nxt['open'], np.nan)          # open d+1 -> open d+2
df['r_vix'] = vix.reindex(df.index).shift(-1) - vix.reindex(df.index)             # VIX change d -> d+1
df = df.dropna(subset=['r_ss']).loc['2013-01-01':]
print('sample', df.index.min().date(), df.index.max().date(), len(df))
out = []
for col in ['r_ss', 'r_os', 'r_oo', 'r_vix']:
    m = df[['z', col]].dropna()
    ic = m['z'].rank().corr(m[col].rank()); icp = m['z'].corr(m[col])
    dec = pd.qcut(m['z'], 10, labels=False, duplicates='drop')
    tbl = m.groupby(dec)[col].mean()
    sgn = np.sign(m['z'] - m['z'].expanding(250).median()).fillna(0)  # sign vs causal median (level-free)
    pnl = sgn.shift(0) * m[col] * 1000.0
    changes = sgn.diff().abs().fillna(0)
    cost = changes * 52.0  # $50 half-spread + $1.70 fees per side per contract, per unit of position change
    net = pnl - cost
    sh = lambda s: s.mean() / s.std(ddof=1) * np.sqrt(252)
    out.append({'ret': col, 'n': len(m), 'IC_spearman': ic, 'IC_pearson': icp, 'dec1': tbl.iloc[0], 'dec10': tbl.iloc[-1],
                'sign_sharpe_gross': sh(pnl), 'sign_sharpe_net': sh(net), 'flips_per_year': changes.gt(0).sum() / (len(m) / 252),
                'by_year_pos_net': int(sum(g.sum() > 0 for _, g in net.groupby(m.index.year)))})
print(F.fmt(pd.DataFrame(out).set_index('ret'), '{:.3f}'))
# also raw sign of z (above/below 0) and continuous z
m = df[['z', 'r_os']].dropna()
for name, pos in [('sign(z)', np.sign(m['z'])), ('z clipped [-2,2]', m['z'].clip(-2, 2))]:
    pnl = pos * m['r_os'] * 1000; print(name, 'gross Sharpe open->settle', round(pnl.mean()/pnl.std(ddof=1)*np.sqrt(252), 3), 'mean pos', round(float(pos.mean()), 3))
# yearly IC for r_os
yr = df.groupby(df.index.year).apply(lambda g: pd.Series({'n': len(g), 'IC_os': g['z'].corr(g['r_os'], method='pearson'), 'IC_ss': g['z'].corr(g['r_ss'], method='pearson'), 'IC_vix': g['z'].corr(g['r_vix'], method='pearson')}))
print(F.fmt(yr, '{:.3f}'))
print('z stats', df['z'].describe().round(3).to_dict())
