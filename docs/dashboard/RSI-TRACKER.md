# RSI tracker (DASH-RSI-001)

The dashboard's `RSI` function (`RSI <GO>`, `g z`, rail mark `RSI`; route `/rsi/{live|evolution|architecture}`) shows
the two-layer RSI loop of `docs/architecture/10-RSI指南-信息指标优先与两层循环.md` as mapped by
`docs/architecture/11-RSI-v4落地方案-信息指标循环.md`. Its UI follows the Analyst Desk RSI tab
(`~/quant/refs/rsi-tracker-pictures/`) inside the Bloomberg shell: a navy canvas with a faint grid, rounded
node cards, and an accent colour per role. Cyan marks the champion or the current item. Green is accepted / gate,
red dashed is rejected, grey is a reference or undecided, purple is the outer loop, amber is decide or the critic,
red is the test zone and blue is live.

Commands: `RSI <GO>` opens Live, `RSI evo <GO>` opens Evolution and `RSI arch <GO>` opens Architecture.
Keys: `1` / `2` / `3` switch the sub-view, `j` / `k` move between steps or versions, `Enter` opens the detail
pane and `Esc` closes it. The strip search filters versions (Evolution and Architecture) or agents and messages (Live).

Screenshots (live data, 2026-11-17, round 1 = v002):
`docs/dashboard/screenshots/rsi-live.png`, `rsi-evolution.png`, `rsi-evolution-detail.png` and `rsi-architecture.png`.

## Endpoints (read-only, `dashboard/api/routers/rsi.py`, `dashboard/api/adapters/rsi.py`)

| endpoint | what | client poll |
|---|---|---|
| `GET /api/rsi/live` | the in-flight round (latest non-reference version with no journal line): 12 steps with state `pass / fail / running / pending / skipped`, timestamp, one-line result, source file; running `python -m eval.rsi <cmd>` / `eval.rsi.gate` processes (from `/proc`, deduplicated, elapsed); hub agents with role / model / state / last message; the last 50 hub messages (from / to / type / subject / time); recent TASKS.md lines; RSI ledger notes; the journal tail | 5 s |
| `GET /api/rsi/evolution` | versions grouped by harness revision (H1, H2 …, from `version.json` `rules_revision`); parent edges; status `champion / accepted / rejected / reference / undecided` and its source; score; steps; hypothesis / changes / expected change; A/A noise header | 10 s |
| `GET /api/rsi/architecture` | outer loop nodes (auditor, proposal, decision, engineer, harness Hn) with state; inner step nodes with the role / model, `×count` = non-reference versions that finished the step, and the in-flight versions currently at it; zone rows (explore / decide / gate / test / live) with sample counts; one event per (version, zone step) with timestamp; the Analysis chain of the current round (version → proposer → critic → runner steps → gate → record) | 7 s |
| `GET /api/rsi/journal` | `rsi/journal.jsonl`, newest first, with the hash-chain check (same rule as the judge's `eval/rsi/journal.verify`) | — |

The hub is fetched through the existing proxy fetcher (`overview.hub_fetch`, `/api/activity`) and cached for 2 s.
If the hub is down the endpoint still returns 200 with `hub.available = false` and empty agent and message lists.
If `/proc` cannot be read, the process list is empty.

## Data sources

| what | where | notes |
|---|---|---|
| versions | `<player>/rsi/versions/<id>/version.json` | `r-*` = reference (never champion); `v001` = baseline champion until the journal accepts another |
| lint, smoke | `<player>/rsi/runs/<id>/smoke_summary.json` | lint is embedded in the smoke summary |
| visibility | `~/quant/ext/rsi-critic/<id>_visibility.json` | `result` contains PASS / FAIL |
| early | no file (the runner prints it) → TASKS.md round line, else implied PASS once `explore_summary.json` exists | |
| explore | `<player>/rsi/runs/<id>/explore_summary.json` | per-sample `explore.jsonl` (8 MB) is not read |
| decide | `<player>/rsi/runs/<id>/decide_line.json` | the ONE agent-visible line |
| rerun, gate | no player-side file → TASKS.md round line, the journal, or a running process | |
| record | `<player>/rsi/journal.jsonl` | `status` `accepted / eliminated / rejected:<step>` overrides the step states |
| zones | `~/quant/harness-eval-dev/eval/rsi/zones/<split>/*.json` | only `n`, the strata counts and `sealed` are read; fallback to the H1 counts (1202 / 1023 / 1195 / 374) |
| harness revisions | `<player>/rsi/HARNESS_REVISIONS.md` | `## Hn — title (date)` + `**Status:**` |
| A/A noise | `<player>/rsi/noise.json` | header fields only |
| processes | `/proc/*/cmdline` + `/proc/<pid>/stat` | only the python process counts (not the `uv run` / `timeout` wrappers) |
| agents, messages | Orca hub `http://127.0.0.1:8901/api/activity` (`DASH_HUB_URL`) | role from the agent name: `rsi-round-*` proposer, `rsi-critic-*` critic, `judge-*` / `player-rsi-*` engineers, `JaneStreet-RSI` coordinator |
| TASKS / ledger | `<player>/TASKS.md` (bullet lines), `TRIAL_LEDGER.jsonl` via the existing ledger parser (kinds note / prereg / gate / adopt / audit mentioning RSI) | TASKS stamps are coordinator wall clock, converted from `DASH_TASKS_TZ` (default America/Los_Angeles) to UTC |

`<player>` is the checkout that runs the loop: `$DASH_RSI_PLAYER`, else this repo if it has `rsi/runs/`, else
`~/quant/quant-vol-rsi` (`rsi/runs` is git-ignored, so a worktree has none). Overrides: `DASH_RSI_JUDGE`,
`DASH_RSI_CRITIC`, `DASH_RSI_SPLIT` (default `h1s1`).

**Score** = paired QLIKE difference `d` = opponent − candidate (> 0: the candidate forecasts better) on the deepest
zone reached. That is decide vs the champion (parsed from the decide line), else explore vs the parent. References
are scored on explore vs v001.

**Status before the journal line:** `rejected` if any step summary failed, else `undecided`. Once the journal line
exists it decides the status.

## Deliberately NOT shown

* Decide, rerun and gate per-sample results. These are judge-private (`private_dir`, the gate archive). The tracker
  shows only decide's one-line summary, the rerun / gate verdict words the coordinator wrote in TASKS.md, and the
  journal line.
* The test zone: only its sample count and "sealed" are shown. No dates and no results.
* The zone sample lists (dates) of explore, decide and gate. Only the header counts are shown.
* Any PnL. The RSI inner loop is the information layer (QLIKE). Monetisation is after the gate, through Rubric D +
  lockbox.

## Stubbed until the journal has records

* `rsi/journal.jsonl` is empty, so the status of every version comes from the run summaries and the champion is
  `v001` by definition. The Live journal tail, the `record` step and the auditor's round count (`0 under H1`, next
  audit at round 8) are placeholders until round 1 is recorded.
* The outer loop's *proposal* count is derived from HARNESS_REVISIONS.md statuses that say "proposed" and are not
  adopted. There is no proposal file yet. *Decision* and *engineer* read "adopted Hn" from the same file.
* Rerun and gate leave no player-side file. Between the end of a rerun / gate process and the coordinator's TASKS.md
  or journal line, the step shows `pending`.
* The Evolution view has one revision column (H1). A second column and the `≠` separator appear once a version
  carries `rules_revision: H2`.
