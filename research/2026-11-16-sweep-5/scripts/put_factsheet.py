# Cboe PUT factsheet (as of 2026-10-31) calendar-year total returns, PRE-CUTOFF YEARS ONLY (2011-2024);
# 2025 and every trailing/annualised figure on the sheet are post-2025-06-30 and are NOT used (iron rule 5).
import numpy as np
yrs = list(range(2011, 2025))
put = [6.2, 8.1, 12.3, 6.4, 6.4, 7.8, 10.8, -5.9, 13.5, 2.1, 21.8, -7.7, 14.3, 17.8]
spx = [2.1, 16.0, 32.4, 13.7, 1.4, 12.0, 21.8, -4.4, 31.5, 18.4, 28.7, -18.1, 26.3, 25.0]
def g(sel):
    p = np.prod([1 + put[i] / 100 for i in sel]) ** (1 / len(sel)) - 1
    s = np.prod([1 + spx[i] / 100 for i in sel]) ** (1 / len(sel)) - 1
    x = np.array([spx[i] for i in sel]); y = np.array([put[i] for i in sel]); b = np.polyfit(x, y, 1)
    return f"PUT {100*p:5.2f} %/yr  SPXTR {100*s:5.2f} %/yr  annual-OLS beta {b[0]:.2f} intercept {b[1]:+.2f} pp  PUT>SPXTR years {sum(y > x)}/{len(sel)}"
I = {y: i for i, y in enumerate(yrs)}
for name, s in [("2011-2023", range(2011, 2024)), ("2016-2023", range(2016, 2024)), ("2011-2023 ex-2020", [y for y in range(2011, 2024) if y != 2020]),
                ("2011-2023 ex-2022", [y for y in range(2011, 2024) if y != 2022]), ("2011-2024", range(2011, 2025))]:
    print(f"{name:18s}", g([I[y] for y in s]))
