# Frozen-evaluator gate logs (coordinator evidence)

Each `<trial>_<component>.log` is the stdout of `sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component <X> --workspace <worktree>` run by the judge/coordinator session before the corresponding ledger `gate` record; `master_<sha>_all.log` are post-merge full-rubric audits. Copied from the coordinator scratchpad on 2026-11-12 after REDTEAM-002 flagged that gate evidence lived only there. New gate logs are written to `/tmp/harness-gates/` (judge-writable) and copied here at adopt time.
