"""Research-sweep activity / notional arithmetic. Store.as_of ONLY, futures_daily + macro_events tables (small).
No bars_1m, no engine, no evaluator. As-of the public cutoff."""
import sys
from pathlib import Path
import pandas as pd, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from src.data.store import Store
CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
st = Store("/home/fredw/quant/quant-vol-rsi/data/canonical")
print("tables:", st.tables())
fd = st.as_of(CUTOFF, None, ["close", "settle"], table="futures_daily")
print("futures_daily rows", len(fd), "cols", list(fd.columns))
CLOSE=[c for c in fd.columns if "close" in c.lower()][0]; SETTLE=[c for c in fd.columns if "settle" in c.lower()]; SETTLE=SETTLE[0] if SETTLE else CLOSE; print("using", CLOSE, SETTLE)
fd["ny"] = pd.to_datetime(fd["event_time"], utc=True).dt.tz_convert("America/New_York").dt.date
es = fd[fd["instrument_id"].str.startswith("ES.F.")].copy()
vx = fd[fd["instrument_id"].str.startswith("VX.F.") & (fd["source"].astype(str).str.startswith("cboe"))].copy()
# ES notional by year: front contract = earliest expiry >= date; use close
es["expiry"] = pd.to_datetime(es["instrument_id"].str[5:]).dt.date
es = es[es["expiry"] >= es["ny"]]
front = es.sort_values(["ny", "expiry"]).groupby("ny").first()
front["year"] = pd.to_datetime(front.index).year
yr = front.groupby("year")[CLOSE].median()
print("\nES front median close by year and 1-lot notional (x50) and the 1x round trip ($31) in bp:")
for y, c in yr.items():
    print(f"{y}: close {c:8.1f} notional ${c*50:10,.0f}  31$ RT = {31/(c*50)*1e4:5.2f} bp")
# VX front settle by year
vx["expiry"] = pd.to_datetime(vx["instrument_id"].str[5:]).dt.date
vx = vx[vx["expiry"] > vx["ny"]]
vfront = vx.sort_values(["ny", "expiry"]).groupby("ny").first()
vfront["year"] = pd.to_datetime(vfront.index).year
col = SETTLE if vfront[SETTLE].notna().sum() > 100 else CLOSE
vyr = vfront.groupby("year")[col].median()
print(f"\nVX front median {col} by year, 1-lot notional (x1000), $80/side round trip ($160) in bp, and 1 VX tick ($50) in bp:")
for y, c in vyr.items():
    print(f"{y}: {col} {c:6.2f} notional ${c*1000:9,.0f}  160$ RT = {160/(c*1000)*1e4:6.1f} bp   tick = {50/(c*1000)*1e4:5.1f} bp")
# macro events per year
me = st.as_of(CUTOFF, None, ["event_ts"], table="macro_events")
me["ny"] = pd.to_datetime(me["event_ts"], utc=True).dt.tz_convert("America/New_York")
me["year"] = me["ny"].dt.year
print("\nmacro_events per year (instrument counts):")
print(me.groupby(["year", "instrument_id"]).size().unstack(fill_value=0).to_string())
# ES expiry Fridays and third Fridays per year 2010-06..2025-06
from src.etl.sessions import es_quarterly_expiry
print("\nES quarterly expiries 2010-2025 (count):", sum(1 for y in range(2010, 2026) for m in (3,6,9,12)))
