"""Guard against the CPython 3.12 traced-line cost cliff in ``event_driven.run`` (INFRA-B-000008 B13 regression).

CPython 3.12 instruments each instruction's line number as an int8 delta ``line - co_firstlineno - (offset >> 4)``;
an instruction whose delta does not fit falls back to ``PyCode_Addr2Line``, a linear scan of the line table on EVERY
traced line event. Untraced runs do not care, but under coverage (the judge's B13 runs the suite with ``--cov``) a
``run()`` whose event loop sits past the cliff ran ~2x slower and blew the mixed-toy 120 s wall budget. Comment lines
and helper closures inside ``run()`` push the loop's deltas up; keep bulky helpers at module level.
"""
from __future__ import annotations

import sys

import pytest

from src.backtest import event_driven as ed

pytestmark = pytest.mark.skipif(sys.version_info[:2] != (3, 12), reason="CPython 3.12 line-instrumentation layout")


def _deltas() -> list[int]:
    co = ed.run.__code__
    return [line - co.co_firstlineno - (off >> 4)
            for s, e, line in co.co_lines() if line is not None for off in range(s // 2, e // 2)]


def test_run_line_deltas_invariant_fit_int8_with_margin() -> None:
    d = _deltas()
    assert max(d) <= 110, f"run() line delta {max(d)} is near the int8 cliff (127): move helpers out of run()"
    out = sum(not (-127 < x <= 127) for x in d)
    assert out <= 0.01 * len(d), f"{out}/{len(d)} run() instructions pay the linear line-table scan when traced"
