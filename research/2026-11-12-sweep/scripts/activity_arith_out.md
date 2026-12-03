# activity_arith.py output (Store.as_of only; futures_daily + macro_events; as-of 2025-06-30 23:59:59 UTC; run 2026-11-11; peak RSS ~0.33 GB)
```
tables: ['bars_1m', 'futures_daily', 'futures_stats', 'index_daily', 'macro_events', 'secondary_bars']
futures_daily rows 76056 cols ['instrument_id', 'event_time', 'available_ts', 'valid_from', 'valid_to', 'knowledge_from', 'knowledge_to', 'source', 'source_seq', 'close', 'settle']
using close settle

ES front median close by year and 1-lot notional (x50) and the 1x round trip ($31) in bp:
2010: close   1125.0 notional $    56,250  31$ RT =  5.51 bp
2011: close   1280.2 notional $    64,012  31$ RT =  4.84 bp
2012: close   1376.8 notional $    68,838  31$ RT =  4.50 bp
2013: close   1648.2 notional $    82,412  31$ RT =  3.76 bp
2014: close   1932.0 notional $    96,600  31$ RT =  3.21 bp
2015: close   2072.5 notional $   103,625  31$ RT =  2.99 bp
2016: close   2098.1 notional $   104,906  31$ RT =  2.96 bp
2017: close   2432.2 notional $   121,612  31$ RT =  2.55 bp
2018: close   2744.1 notional $   137,206  31$ RT =  2.26 bp
2019: close   2919.0 notional $   145,950  31$ RT =  2.12 bp
2020: close   3276.0 notional $   163,800  31$ RT =  1.89 bp
2021: close   4294.5 notional $   214,725  31$ RT =  1.44 bp
2022: close   4042.1 notional $   202,106  31$ RT =  1.53 bp
2023: close   4321.2 notional $   216,062  31$ RT =  1.43 bp
2024: close   5464.0 notional $   273,200  31$ RT =  1.13 bp
2025: close   5922.6 notional $   296,131  31$ RT =  1.05 bp

VX front median settle by year, 1-lot notional (x1000), $80/side round trip ($160) in bp, and 1 VX tick ($50) in bp:
2013: settle  14.80 notional $   14,800  160$ RT =  108.1 bp   tick =  33.8 bp
2014: settle  14.66 notional $   14,660  160$ RT =  109.1 bp   tick =  34.1 bp
2015: settle  16.43 notional $   16,425  160$ RT =   97.4 bp   tick =  30.4 bp
2016: settle  15.80 notional $   15,800  160$ RT =  101.3 bp   tick =  31.6 bp
2017: settle  11.97 notional $   11,975  160$ RT =  133.6 bp   tick =  41.8 bp
2018: settle  15.88 notional $   15,875  160$ RT =  100.8 bp   tick =  31.5 bp
2019: settle  15.70 notional $   15,700  160$ RT =  101.9 bp   tick =  31.8 bp
2020: settle  27.88 notional $   27,875  160$ RT =   57.4 bp   tick =  17.9 bp
2021: settle  20.10 notional $   20,105  160$ RT =   79.6 bp   tick =  24.9 bp
2022: settle  25.79 notional $   25,794  160$ RT =   62.0 bp   tick =  19.4 bp
2023: settle  17.68 notional $   17,676  160$ RT =   90.5 bp   tick =  28.3 bp
2024: settle  15.03 notional $   15,029  160$ RT =  106.5 bp   tick =  33.3 bp
2025: settle  19.20 notional $   19,199  160$ RT =   83.3 bp   tick =  26.0 bp

macro_events per year (instrument counts):
instrument_id  MACRO.CPI  MACRO.FOMC  MACRO.NFP
year                                           
2008                  12          11         12
2009                  12           8         12
2010                  12           9         12
2011                  12           8         12
2012                  12           8         12
2013                  12           8         12
2014                  12           8         12
2015                  12           8         12
2016                  12           8         12
2017                  12           8         12
2018                  12           8         12
2019                  12           9         12
2020                  12           9         12
2021                  12           8         12
2022                  12           8         12
2023                  12           8         12
2024                  12           8         12
2025                   6           4          6

ES quarterly expiries 2010-2025 (count): 64
```
