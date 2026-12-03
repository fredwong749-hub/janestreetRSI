"""F3-PANEL-005 R4 (Critic) LABELLED DIAGNOSTIC, not a rule, no new config counted as a candidate: does the engine's
next-row-open fill rule (both cards' item 6 / item 4) explain the gross? Re-runs G0 of F3-000006 and F3-000007 with every
option leg filled at the CLOSE of its fill row instead of its open (debate 5's convention, not executable in the engine:
the decision is visible only at D+1 00:00:01 UTC, so a close fill on E is the same row's close, which the engine does not
offer). Store.as_of only via the cached ladders of wing_lib; UNVALIDATED.

Usage: uv run python docs/knowledge/F3/scripts/f3_panel5_fillcheck.py > docs/knowledge/F3/scripts/f3_panel5_fillcheck_out.md
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import f3_000005_vrp as F5  # noqa: E402
import f3_000006_strip as S6  # noqa: E402
import f3_000007_skew as S7  # noqa: E402


def main() -> None:
    base, lads, extra = W.load_all2()
    ct = F5.cycle_table(base, lads)
    idx = F5.sample_index(base, ct)
    lads_c = {}
    for T, lad in lads.items():
        l2 = copy.copy(lad)
        l2.open = {cp: lad.close[cp].copy() for cp in "PC"}
        lads_c[T] = l2
    P = print
    P("# F3-PANEL-005 R4 labelled diagnostic: next-row OPEN fills (engine rule, every K line) vs the same row's CLOSE\n")
    P("G0 of each card, engine 1x cost line (costs-1.1.0 SPXO incl. sqrt impact; the cost is quoted on the row's close either way). "
      "UNVALIDATED stand-in; not a rule, not a config.\n")
    P("| book | fill | SR 0x | SR 1x | SR 3x | gross USD | cost USD | short/strip legs | wing/cap legs | long call | ES |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for lab, fn in (("F3-000006 G0", lambda L: S6.run_member(base, L, ct, h=1)),
                    ("F3-000007 G0", lambda L: S7.run_member(base, L, ct, extra))):
        for fl, L in (("open (engine)", lads), ("close (diagnostic)", lads_c)):
            a, _ = fn(L)
            g = (a["g_short"] + a["g_put"] + a["g_long"] + a["g_es"])[idx]
            c = (a["cBi"] + a["ces"])[idx]
            P(f"| {lab} | {fl} | " + " | ".join(f"{V.sharpe(F5.series(base, a, idx, 'Bi', m).to_numpy()):.3f}" for m in (0, 1, 3))
              + f" | {g.sum():,.0f} | {c.sum():,.0f} | {a['g_short'][idx].sum():,.0f} | {a['g_put'][idx].sum():,.0f} | {a['g_long'][idx].sum():,.0f} | {a['g_es'][idx].sum():,.0f} |")
    P("\nReading: the difference between the two rows of a book is the open-to-close move of the fill day plus the GTH/RTH "
      "print difference; if the close rows were positive and the open rows not, the fill rule would be the cause.")


if __name__ == "__main__":
    main()
