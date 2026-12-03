"""Volatility agent compute engine (VOL-ML-001): EXPLORATION, not a scored trial.

Modules
-------
* ``data``     -- the ONLY place that touches canonical data, and only through ``Store.as_of``: daily SPX session stats
                  (``bars_1m``), index closes (``index_daily``), VX term (``futures_daily`` via the registered splice),
                  the macro calendar and a compact SPX option-chain panel (``options_eod``).
* ``cache``    -- derived artefacts under ``var/volagent/`` (git-ignored); never canonical data.
* ``features`` -- pure registry-style feature functions on the daily base frame.
* ``targets``  -- the three learning targets (two are fitted in the grid; T3 is defined only).
* ``payoffs``  -- mark-free option payoffs from the 16:00 EOD quotes (P1 / P2 / P3) for the SHORT side.
* ``grid``     -- the manifest-first <= 16-configuration XGBoost / CPCV runner and the heat map.

Every PnL produced here is UNVALIDATED (CLAUDE.md rule 6) and EXPLORATION: its only legitimate use is to choose ONE
spec to pre-register later (the coordinator's decision).
"""
