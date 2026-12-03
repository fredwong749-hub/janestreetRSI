# Inner-loop brief template (H1.1 rule 3)

The coordinator fills the bracketed fields and changes nothing else. No thresholds, no targets, no "SPECIFICS", no
carried-forward blocks from earlier rounds. Every rule the agent must follow lives in the judge's skills
(`eval/rsi/skills/`), delivered to the agent by the runner; this brief only says where things are.

```
Task RSI-ROUND-[NNN] (inner loop round [N], harness revision [H1.1]). Run [run id]. You are an Opus worker in a fresh
worktree of ~/quant/quant-vol-rsi (branch from master). Report with `orca-ide orchestration worker_done`; `ask` only
for a blocker.

Champion: h_rth [vXXX], h_gap [vYYY]. Parent of your version: [vXXX] (or another accepted version, your choice, say why).
Your version id: [vNNN]. Declared target: [h_rth | h_gap] (one).

Read, in this order: rsi/README.md, rsi/HARNESS_REVISIONS.md (the revision in force), the judge's skills
00-task … 40-harness (files under ~/quant/harness-eval/eval/rsi/skills/, read-only), the last
8 records of rsi/journal.jsonl, rsi/versions/[parent]/.

Deliver: rsi/versions/[vNNN]/{version.json, pipeline.py, params.json}, lint clean
(`cd ~/quant/harness-eval && uv run --frozen --no-sync python -m eval.rsi lint --player <your worktree> --version [vNNN]`),
one change vs the parent, version.json's hypothesis / expected_change / constants (inherited / new / pit) filled in.
You may run explore-zone diagnostics only (`eval.rsi explore` is run by the coordinator; ~/quant/ext and
~/quant/rsi-archive are out of bounds; no labels outside explore).

Hard rules: write only under rsi/versions/[vNNN]/; no edits to eval/, rubrics/, lockbox/, holdout/,
TRIAL_LEDGER.jsonl, rsi/journal.jsonl, rsi/HARNESS_REVISIONS.md; no network; no spending.
worker_done: commit hash, version id, declared target, one-paragraph hypothesis, constants line.
```
