# AUDIT-RSI-001: independent audit after 8 inner-loop rounds (H1, split h1s1)

2026-11-17. Auditor: AUDIT-RSI-001 (Opus worker, run run_e17ea14a45fa, task task_214e00301af0). Branch `audit-rsi-001`
from master 650f129. **This audit changes nothing in the harness.** It reads, recomputes and proposes. Only the
human approves a revision (docs/architecture/10 §外层循环).

## 0. What I read, and what I could not read

| source | read? | note |
|---|---|---|
| docs/architecture/10, 11; rsi/HARNESS_REVISIONS.md; rsi/journal.jsonl (8 records); rsi/noise.json | yes | |
| rsi/versions/*/version.json, params.json, pipeline.py (v001–v009, r-level, r-bar) | yes | params.json read in full for the fitted constants |
| master `rsi/runs/<id>/{explore.jsonl, explore_summary.json, smoke_summary.json, decide_line.json}` | yes | r-bar, v002–v007, v009 (v008 has smoke only: eliminated at early) |
| `~/quant/rsi-private/h1s1/<id>__vs__<champ>/decide.json`, `rerun.json` | yes | 7 decide files; per-sample QLIKE in `report.stats._q`. **No number from them is copied into any version directory.** |
| `~/quant/ext/rsi-critic/v00*_visibility.json` | yes | v002–v008 (v009 has changes/smoke files only) |
| agents' reports | yes | `RSI-ROUND-00{1,2,3,4,6,8}-report.md` in each worker's scratchpad; rounds 5 and 7 left no report file. Their `worker_done` bodies are in the transcripts. |
| agents' transcripts | yes | Claude transcripts of rsi-round-001..008 and rsi-critic-001..008 under the Windows-profile projects dir. I parsed tool calls and the dispatch briefs; I did not read every message. |
| Orca terminal logs | no | not found on disk |
| TASKS.md, TRIAL_LEDGER.jsonl seq 203–218 | yes | |
| judge dev: `eval/rsi/ruler.py`, `docs/rsi/DECISIONS-004.md`, `eval/rsi/skills/25-lessons.md` | yes, read-only | to match the NW definition and trace the cache incident |
| gate | one-liners only | as quoted in journal records 1 and 5. I did not open `~/quant/rsi-archive`. |

Recomputation: my own scripts, which are not in the repo. QLIKE = rv/h − ln(rv/h) − 1. Paired d = QLIKE(opponent) −
QLIKE(candidate), ordered by date, with Newey–West(5) Bartlett se, the same estimator as `ruler.newey_west_se`. For
decide, `decide.json` holds per-sample QLIKE and forecasts but no labels. I recovered each decide label rv by solving
both QLIKE roots for every version that forecast that date and taking the common root: 1020/1020 dates, 0 ambiguous.
That recovery is used only for the level-rescale reference in §2.

## 1. Recomputed numbers vs the journal

**Explore (candidate vs parent, n 1202, from explore.jsonl):**

| version (parent) | d | NW se | t | changed | event t | highvol t | quiet t | journal |
|---|---|---|---|---|---|---|---|---|
| r-bar (v001) | 0.01731 | 0.00438 | 3.95 | 99.3 % | 2.89 | 0.26 | 2.99 | (build note 203) match |
| v002 (v001) | 0.03016 | 0.00603 | 5.00 | 99.3 % | 3.35 | 0.51 | 4.12 | match |
| v003 (v001) | 0.03242 | 0.00502 | 6.46 | 100 % | 3.15 | 1.97 | 5.24 | match |
| v004 (v002) | 0.00358 | 0.00161 | 2.22 | **26.7 %** | −0.05 | 1.76 | 1.72 | match, except the journal says "30 % changed", which is the share inside the target strata; overall it is 26.7 % |
| v005 (v002) | 0.00548 | 0.00179 | 3.05 | 99.3 % | 0.23 | 1.95 | 2.55 | match |
| v006 (v002) | 0.00195 | 0.00090 | 2.17 | 100 % | 0.41 | 0.02 | 2.32 | match |
| v007 (v006) | 0.00125 | 0.00079 | 1.58 | 49.2 % | −0.10 | 0.46 | 1.73 | match |
| v009 (v006) primary | 0 exactly | 0 | n/a | **0 % of h_rth** | | | | match. `explore_summary.changed_share_all` = 1.0 because the identical rule counted h_gap changes |
| v009 gap metric | 0.07951 | 0.03479 | 2.29 | n 1196 | | | | match (gap QLIKE 1.5930 vs base 1.6725) |

**Decide (candidate vs champion, n 1020, from decide.json):** every mean, se and t matches the journal and the stored
report to the printed digits.

| pair | d | se | t | decide | **share of Σd from 2015-08-21** | d, t without week 2015-34 |
|---|---|---|---|---|---|---|
| v002 vs v001 | 0.05084 | 0.01537 | 3.31 | PASS | 27 % | 0.0372, 5.22 |
| v003 vs v001 | 0.05278 | 0.01759 | 3.00 | PASS | 31 % | 0.0364, 5.98 |
| v003 vs v002 (prefix 198) | −0.00002 | 0.00574 | −0.00 | FAIL | not in prefix | |
| v004 vs v002 | −0.00038 | 0.00220 | −0.17 | FAIL | −308 % (day d −1.19) | 0.0009, 0.49 |
| v005 vs v002 | 0.00163 | 0.00270 | 0.60 | FAIL | **104 %** | −0.0003, −0.14 |
| v006 vs v002 | 0.00528 | 0.00206 | 2.57 | PASS | 31 % | 0.0034, 3.91 |
| v007 vs v006 | 0.00337 | 0.00347 | 0.97 | FAIL | **90 %** | 0.0001, 0.08 |

**A/A:** `noise.json` (v006, n 60, two cache-off runs) has se 0 at every prefix. I checked this independently: the
same version's h_rth for the same date appears in several decide files from separate runs (v001, v002, v006 as
champion or candidate). Across 5515 such pairs there were 0 mismatches. Every rerun.json shows keep 100 %, same side
100 %, drift 0.00. The versions are deterministic.

**Record-keeping discrepancies (minor):** (a) v004's "30 % changed", see above. (b) Journal record 5 says v006 had
"no constant fitted on explore". v006's *change* (HAR-RS) is fitted point in time, but v006 still carries v002's four
explore-fitted constants (`lc_a, lc_har, lc_iv, lc_smear`, params.json identical to v002's). Its explore t is
out-of-sample only for the increment, not for the whole model. (c) TASKS.md timestamps disagree with the journal and
ledger `ts` by hours: TASKS says "07:25 v006 ACCEPTED", while the journal and ledger say 12:11 UTC = 04:11 PST. Use
the journal and ledger clocks.

## 2. The five questions

### (1) 度量有效吗: is the ruler doing its job?

* **Paired QLIKE + NW(5): arithmetic correct, but the decide verdicts rest on one day.** On decide, the session after
  **2015-08-21** (D+1 = 2015-08-24) has rv/h ≈ 21 for v006. The largest explore ratio is 5.5. QLIKE grows linearly in
  rv/h for under-forecasts, so that one sample is worth 1.7–16.5 QLIKE units. It carries 27–31 % of every accepted
  version's decide gain, 104 % of v005's and 90 % of v007's. v007's d/se of 0.97, "just under the line", is 0.08
  without that week. The accept decisions themselves survive: v002 and v006 have *higher* t without week 2015-34
  (5.22, 3.91), and the rejections stay rejections. What the day distorts is the **per-stratum diagnosis**: decide
  "highvol" (n 164) contains it. v005's highvol +0.0175 becomes +0.0070 without the day, v007's +0.0205 becomes +0.0016,
  and v002's +0.133 becomes +0.049. The ruler already computes the robust number: `lowo_min` (leave-one-week-out) equals
  the ex-week-2015-34 mean in every file. But the decide line never shows it and no rule uses it.
* **NW(5) vs iid se:** nearly identical (v002 decide 0.0154 vs 0.0150), so autocorrelation is not the issue; the
  heavy tail is.
* **A/A and rerun are vacuous in H1.** The versions are deterministic code, so the A/A se is 0 (`d/aa_se = n/a` on
  every line) and the rerun reproduces decide by construction (100 % kept, 3 times). The binding noise is the sampling
  noise between zones, and it is large: the same v002-vs-v001 change gives d 0.030 on explore and 0.051 on decide.
* **identical / activity rules** work for h_rth. One defect: for v009 the identical rule passed on h_gap changes
  (`changed_share_all` 1.0) while h_rth was byte-identical. "Target outputs" should name the target.
* **Decide / gate thresholds.** d/se ≥ 1.0 lets a null change through 16 % of the time at decide and again at gate.
  The two are not independent; the null false-accept rate is about 2.5 % if they were. Over 8 rounds that is about
  0.2 expected false accepts, which is acceptable. The thresholds were not the binding constraint: no decide verdict
  sat between t 1.0 and 2.5 except v007's day-driven 0.97.
* **The bar is weak in level.** r-bar over-forecasts. Its QLIKE-optimal scale on explore is c = 0.891, and a
  `c·r_bar` gains 0.011 (t 3.6) over raw r-bar. Against `0.891·r_bar`, v002's explore lead shrinks from 0.0078 to
  **0.0013 (t 0.68)**. On explore, then, "beats the bar" is mostly "the bar is mis-levelled". Two further gaps:
  r-level rescales the HAR benchmark, not the champion; and r-bar's k came out at 1.0, so the bar has no event bump.
* **Are the zones still clean?** Three channels, in order of weight:
  1. **The labels are public prices.** Every agent has a shell and `Store.as_of`. The round-8 agent rebuilt `rv` (and
     gap2) for every NYSE session 2008-01-02..2025-06-30 from `bars_1m` (`build.py`, transcript 12:30 UTC). That covers
     decide, gate and the test tail. It scored only explore rows, and it needed the full history as HAR input.
     The round-2 agent likewise pulled ES evening bars for all dates. With interleaved weeks, any version legitimately
     reads decide-week RV as history. JUDGE-RSI-005 seals the *cache*, but it cannot seal the *labels*.
  2. **Round-3 disclosure (ledger 212).** Weekday means of non-explore labels, pooled over decide + gate + test, nothing
     fitted. v004 was then rejected at decide anyway. Agent-uid read access to `~/quant/ext/rsi-measure-h1s1` existed
     for rounds 1–8. The transcripts show that only round 3 opened it, at 09:40 UTC; the critics open
     `~/quant/ext/rsi-critic` by design. The fix (JUDGE-RSI-005) is still unmerged: TASKS says the migration is held for
     the human.
  3. **Designer memory.** MEMORY-PROBE-001: the model recalls the whole period near-verbatim.
  So zone integrity is enforced only on the *runner-output* channel. Against the designer it rests on convention.
* **Is the test tail still usable?** Yes as a one-shot measurement of the *code*, because no version was ever scored on
  it. But it is not "unseen": its labels were computed in a round-8 scratchpad and pooled in round 3, and the model
  remembers it. Report it with that caveat. The only clean holdout is the lockbox (2025-07+).

### (2) 信号是真的还是机械的: are v002 and v006 real?

| comparison | raw d (t) | after rescaling **both** sides by their own QLIKE-optimal c | rescale gain alone |
|---|---|---|---|
| explore v002 vs v001 | 0.0302 (5.0) | 0.0290 (4.77) | v001: 0.0012 (t 1.07) |
| decide v002 vs v001 | 0.0508 (3.31) | 0.0514 (3.35) | v001 at its explore c 0.952: −0.0025; oracle decide c 1.025: 0.0003 |
| explore v006 vs v002 | 0.0020 (2.17) | 0.0020 (2.21) | v002: 0.0000 |
| decide v006 vs v002 | 0.0053 (2.57) | 0.0049 (2.78) | v002 oracle c 1.041: 0.0008 (t 0.6) |

Neither gain is level. A constant-rescale reference, even with c chosen *in-sample on decide*, recovers ≤ 0.0008 of
QLIKE. The log Mincer–Zarnowitz slopes are 0.96–1.03 everywhere.

* **v002** is information, namely IV²: v002 beats `c·HAR` by 0.029 (t 4.7) and `c·IV²` by 0.012 (t 4.0). Its only
  thin margin is over a *level-corrected* bar (0.0013, explore, see (1)). So the information is "HAR and IV² combined";
  the log-linear form adds little over a calibrated linear blend.
* **v006** (signed semivariances) is a small real increment. It survives the rescale, it holds without week 2015-34
  (t 3.91), and the gain is positive in 11 of 14 years on decide. But it is a magnitude effect: only 49 % of decide days
  have d > 0. The RS⁻ coefficient (~0.3) > RS⁺ (~0.05) seen by the critic matches the literature.

### (3) 搜索在往哪走: where is the search going?

| v | change | kind | explore-fitted new constants | explore t → decide t |
|---|---|---|---|---|
| v002 | HAR × IV² in logs | model (encompassing regression) | 4 | 5.00 → 3.31 ✔ |
| v003 | evening ES RV read | new information | 2 (+ clip pctiles) | 6.46 → 3.00 vs v001 ✔; 0.00 vs v002 |
| v004 | calendar clock on IV² for weekend windows | subset correction | 1 | 2.22 → −0.17 |
| v005 | τ = 1 straddle intercept | subset dummy | 2 | 3.05 → 0.60 |
| v006 | HAR-RS semivariances | model (literature) | 0 (point in time) | 2.17 → 2.57 ✔ |
| v007 | IV window shaped by HAR-RS path | model-derived | 0 | 1.58 → 0.97 (0.08 ex-2015-34) |
| v008 | high-vol-conditional IV weight | subset rule, point in time | 0 | early −1.69 |
| v009 | gap forecast rescaled | model | 0 | primary n/a; gap t 2.29 |

* **Mostly models, not rule search.** Every agent cited literature, declared one change, and predicted its own
  changed share well (declared vs actual: v004 25 %/27 %, v006 80 %/100 %, v007 45 %/49 %). Each session lasted 6–12
  minutes with 41–72 tool calls. But three of eight (v004, v005, v008) are **subset rules** (weekend windows, τ = 1,
  high-vol days), which is docs/10's rule-search failure mode.
* **"Explore-fitted constants fail decide; point-in-time passes" is over-read.** Two explore-fitted versions passed
  (v002, v003 vs v001) and two failed. Point-in-time: one passed, two failed. The pattern that fits all eight is
  **effect size and breadth**. Broad changes with explore d ≥ 0.02 survived. Small subset effects (d 0.001–0.006, t
  1.6–3.0) mostly did not, fitted or not. In-sample optimism from fitting 1–2 constants on 1202 samples is much
  smaller than the 0.004–0.005 that v004/v005 lost. Their explore t came from *selecting* the slice after many explore
  diagnostics, which is docs/10's 样本内搜索.
* **The high-vol fixation is partly an artefact, and the coordinator amplified it.** Five candidates were aimed at, or
  judged on, high-vol days: v003's lesson, v004, v005, v007, v008. Their decide "highvol" figures were dominated by
  2015-08-21 (see (1)). Explore highvol has n 184 and no extreme day, and v002 gained only t 0.5 there. The round-5
  brief then gave agents an option "(B) a change aimed at … high-vol days (v003 +0.012, v004 −0.018, v005 +0.0175)".
  The round-4 brief added a "d ≥ 0.01 (t ≥ 3)" heuristic; the round-4 agent's report flags that it conflicts with the
  one-change rule. The round-6/7 briefs added "explore t ≥ 4 if you fit on explore". **Rules were being made in
  dispatch briefs, outside the outer loop.** Briefs grew from 619 to 1921 words, and the round-8 brief still carries a
  "ROUND 3 SPECIFICS" block telling v009 to "copy rsi/versions/v002/".

### (4) 运行健康吗: is the run healthy?

| round | agent session (UTC) | round start → journal | cold compute |
|---|---|---|---|
| 1 v002 | 11-16 17:36–17:43 | ~16 h (harness fixes, human sudo, gate 53 min) | explore 1690 s, decide 902 s, rerun 224 s, gate 3170 s; RSS 5.7 GB |
| 2 v003 | 11-17 06:17–06:29 | ~3.4 h (queued behind v002's gate) | explore 1602 s, decide 1041 s |
| 3 v004 | 09:37–09:47 | 22 min | explore 186 s, decide 106 s (stage cache) |
| 4 v005 | 09:59–10:11 | 19 min | 161 s / 109 s |
| 5 v006 | 10:18–10:28 | 113 min | explore 1174 s, decide 821 s, rerun 215 s, gate 3540 s |
| 6 v007 | 12:11–12:18 | 9 min | 3 s / 2 s (cache) |
| 7 v008 | 12:20–12:27 | 9 min | early only |
| 8 v009 | 12:29–12:37 | 10 min | 1 s |

* Rounds 3–8 ran in 3 hours, and the stage cache works: an unchanged-upstream stage costs seconds. The expensive steps
  are a cold `load_rv`/`fit_har` (≈ 20–28 min explore) and the gate (53–59 min). One round at a time was respected,
  **except rounds 1 and 2, which overlapped**: v003 was written on v001 while v002 waited at the gate. That cost a
  double decide of v003, first vs v001 and then re-decided vs v002, per the queue rule.
* **Stage-cache poisoning** (DECISIONS-004): a data-less worktree's smoke wrote `no_chain` entries under master's keys.
  It was fixed by adding the manifest sha and data root to the key, and by purging 12 405 legacy entries (205 MB).
  Nothing since suggests poisoning: cross-run determinism shows 0/5515 mismatches.
* **Rerun NaN defect** ("kept −inf %") was fixed in df571b3. The H1.1 proposal for the zero-gain rerun edge case is
  still unruled.
* **Self-deadlocked idle loops:** the inline `until ! pgrep -f '…pytest…'` matched its own command line (coordinator
  memory `deps-change-forces-rebuild`). That was on the infra suite, not inside the RSI rounds.
* **Token revocation / login expiry:** I found it documented for 11-11 (STATE.md, memory) but found **no record of it
  during rounds 1–8**. I could not verify the incident named in the brief.
* **Pending human items block structure:** JUDGE-RSI-005 (sealing non-explore caches, decide through a sudo wrapper)
  has been merged-held since 06:10 PST, so rounds 6–8 ran without it. The judge_sync to `rsi-v4-h1.1`, the H1.1 gap2
  label ruling, and `sudo rm -rf /tmp/eval-scratch-*` are also pending.
* Agents wrote into master's working tree: round 8 created `.pkl` files in `~/quant/quant-vol-rsi` and moved them out
  itself.

### (5) 该改什么: proposals, ranked

| # | change | evidence | cost | risk |
|---|---|---|---|---|
| **1** | **Robust decide/gate (H1.1, comparability-preserving).** Print `lowo_min` and the t without the largest-\|d\| week on every decide line and per stratum. Add the rule "d/se ≥ 1.0 **and** t without the top week ≥ 1.0". Journal lessons and briefs quote stratum numbers only from the ex-top-week version. | 2015-08-21 is 27–104 % of every decide Σd. v007 0.97 → 0.08. Highvol "only positive stratum" lessons → near 0. Accept/reject history unchanged under the new rule. | Small: `lowo` already in `ruler.paired_diff`; one rule in `accept.py` + tests. | Low. It could reject a version whose whole gain is one crash week, which is the intended effect. |
| **2** | **Fitting protocol: no explore-fitted constants in the forecast path.** Every constant is either fitted point in time inside the version (expanding window, `ctx.fit_cache`, as HAR does) or cited from pre-2010 literature. Re-express v002/v006's `lc_*` point in time as the first round of H1.1 (a pure re-fit, judged as a candidate). | All eight explore t's are partly in-sample because they inherit v002's 4 constants. Explore would become a clean out-of-sample diagnostic. The lint already demands a source for each number. | One round + a lint rule ("params.json values must come from the harness"). | Point-in-time weights are noisier early (2010–11). This could cost some QLIKE; decide will show it. |
| **3** | **Stop making rules in dispatch briefs. Fix the high-vol steering.** Rules go to skills via HARNESS_REVISIONS only. Briefs are generated from a fixed template + the last 8 journal records, never carrying forward old "SPECIFICS". Add to 25-lessons: "a decide stratum number can be one day; read lowo". Add a **soft high-vol moratorium**: no high-vol-conditional change until #1 is in, and then only with an explore highvol effect shown in a week-blocked 2-fold split. | Round 4–7 briefs ("d ≥ 0.01", "(B) high-vol", "explore t ≥ 4"), stale ROUND 3 block in the round-8 brief, 5 high-vol candidates. | Text only (skills, coordinator template). | Low. |
| 4 | **Level-calibrated references.** r-level := champion × c (not HAR × c). Add r-bar-c := r-bar × c (c on explore) as the bar for decide and gate. | r-bar c = 0.891; v002's explore lead over a calibrated bar 0.0013 (t 0.68). | Small (benchmarks + params). Changes the bar → **H2-level** unless frozen as H1.1 with old numbers kept. | v002/v006 might not have beaten a calibrated bar on decide; unknown, since the auditor cannot compute r-bar there. |
| 5 | **Close the label channel.** (a) Agents get no `Store` shell: diagnosis tools over explore only, which docs/10 already asks for ("agent 没有 shell"). Or (b) an automated transcript scan after each round, flagging any computation of `rv`/`gap2` on non-explore dates. (c) Merge JUDGE-RSI-005 now. For H2, consider decide/gate as **time blocks** after explore rather than interleaved weeks. | Round 8 rebuilt rv to 2025-06-30. Round 3 disclosure. JUDGE-RSI-005 held since 06:10. | (c) is a human step. (b) is a small script. (a) is a tool build (days). H2 re-cut voids comparability. | (a) slows agents. A time-block split loses regime balance. |
| 6 | **Zones after the contamination: keep h1s1 decide/gate. Keep the test tail as one-shot but label it "exposed (pooled weekday means; computed in agent scratch; model memory)".** Do not re-cut for this alone. | Exposure was pooled means, nothing fitted, v004 rejected anyway. | None. | Residual optimism of unknown small size. |
| 7 | **h_gap as a second, separately judged target, after the H1.1 gap2 label fix.** The champion becomes a pair (h_rth version, h_gap version), and gap-only versions use the same decide/gate rules on gap QLIKE. Fix the identical rule so it counts the declared target only. | v009 gap d 0.0795 t 2.29, but by year −0.25 (2015) … +0.50 (2020). Gap QLIKE ≈ 1.6 with zero labels. HARNESS_REVISIONS finding 2 (first-bar open ≈ previous close before the late 2010s). | Label fix + ruler block (exists) + accept rule. | The gap label is noisy; the 2013–15 negatives suggest the label issue, not the model. |
| 8 | **Realisation layer trigger.** Send the champion to one pre-registered Rubric D monetisation trial (counts in N) when its *cumulative* gate gain vs IV² is established and no inner round has been accepted for 4 rounds. v006 qualifies on the first condition now (gate d_iv2 0.03). Run it once now, before more inner rounds. | v006 gate beats IV²; increments since are ≤ 0.005 QLIKE. The earlier P1 straddle family closed on EOD costs (TASKS 2026-11-16 00:20). | One trial + data question (intraday quotes). | Likely negative on EOD costs. That is still the answer the human needs. |
| 9 | **Retire vacuous steps for deterministic versions.** Rerun becomes a determinism check on 20 samples. Replace the A/A floor with a split-half (explore week-blocked) noise figure printed on every line. Repurpose the critic (8/8 PASS, "identifiable by stage presence") to check the declared expected_change and flag explore-fitted constants. | noise.json se 0; 3 reruns at 100 %; critic never discriminated. | Small. | Low. Re-enable rerun and A/A if `ctx.llm` is ever allowed. |
| 10 | **Journal hygiene.** Record overall and target changed shares separately. State "explore-fitted constants: inherited N / new M". Use one clock in TASKS. | §1 discrepancies (a)–(c). | Text. | None. |

Agents' own asks, carried: round 8 asked for a gap ruler (#7). Round 4 flagged that the coordinator's d ≥ 0.01
heuristic conflicts with the one-change rule (#3). Round 7 flagged that VIX-based regime flags mismatch IV² and that
the high regime is thin (#3). Round 2 left two open runner questions: `kind=hour` on a non-Friday (2020-06-30) and
n_ref 17–18 instead of 22. Round 1 left the coordinator's H1.1 rerun edge-case proposal, still unruled.

## 3. Bottom line

The ruler computes correctly, and every journal number I checked reproduces. Both acceptances (v002 = IV²
information, v006 = semivariance asymmetry) are real information gains, not level. They survive a constant rescale and
the removal of the most influential week. What needs fixing before round 9 is how the results are *read and steered*:

1. One crash day (2015-08-21) dominates the decide strata and drove a five-round high-vol search.
2. Rules were legislated in dispatch briefs.
3. Zone isolation against an agent with a shell is only conventional.

**Top three: #1 robust decide, #2 point-in-time fitting protocol, #3 rules out of briefs plus a high-vol moratorium.**
