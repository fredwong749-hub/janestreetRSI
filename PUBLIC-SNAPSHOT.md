# Public snapshot

This repository is a single-commit public snapshot of the project's main
repository at commit 54b6473392d8048721588f47e8f8b499e09fe0cb (master),
taken on 2026-12-03. It carries no history.

The project is an independent personal research project on SPX/VIX
volatility strategies. It is not affiliated with, endorsed by, or connected
to Jane Street or any other firm; the name is only a label.

## What was left out

- `docs/audits/gates/*.log` (judge gate logs, 100 files, 1.66 GB)
- `data/snapshots/*.json` (data snapshot hash manifests, 30 files, 517 MB)
- Five CSV files that carried daily or weekly market values:
  `docs/knowledge/RSI-R/signals_2010_2023.csv`,
  `docs/knowledge/RSI-R/eod_diagnostic.csv`,
  `docs/knowledge/F3/scripts/f3_000013_nights.csv`,
  `docs/knowledge/F3/scripts/f3_000014_vvix_weeks.csv`,
  `docs/knowledge/F3/scripts/comp_l2_weekly.csv`
- `research/2026-11-16-vol-round2/run/trades.parquet` (one row per trading
  day and config with entry implied volatility and spread values)
- `dashboard/web/screenshots/ref/bloomberg-terminal-museum.png` (third-party photo)
- All market data (raw and canonical tables), which never lived in this repository
- The judge repositories (evaluator, rubrics, lockbox, holdout) and the trial ledger

Email addresses in the documents were replaced by `<redacted-email>`.

Commit ids cited in the documents (TASKS.md, STATE.md, docs/, rsi/) refer to
the private history and do not resolve in this repository.

## Licence

No licence is granted. All rights reserved, unless a LICENSE file is added
to this repository later.
