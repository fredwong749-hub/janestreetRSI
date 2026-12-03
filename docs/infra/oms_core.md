# OMS core (INFRA-C-000001; Rubric C1, C2, C3, C6, C8, state-machine half of C12)

Simulation only (no FIX network adapter). Files: `src/oms/{types,state_machine,position_keeper,audit,replay,recovery}.py`,
tests `tests/test_oms_core_*.py`, fixture `tests/fixtures/oms_core/golden_session.json`.
Risk gateway, kill switch, exec algos, recon, alerts and deploy gate are in a separate trial (INFRA-C-000002) and not covered here.

## Data model (`src/oms/types.py`)
- Quantities are `int`; prices are `Decimal` (floats raise `TypeError` at construction). AvgPx is recomputed from live fills, quantized to `1e-10` half-even. A reported AvgPx(6) is accepted within `1e-6` (venue rounding), and the recomputed value is the one stored.
- `Order(cl_ord_id, instrument, side, qty, ord_type, limit_price, tif)`.
- `ExecutionReport` (35=8). Fields and their FIX tags: exec_id 17, exec_type 150, ord_status 39, cl_ord_id 11, orig_cl_ord_id 41, exec_ref_id 19, instrument 55, side 54, order_qty 38, price 44, cum_qty 14, leaves_qty 151, last_qty 32, last_px 31, avg_px 6, poss_dup 43, transact_time 60, text 58. `to_fix()` gives `{tag: wire value}`; `to_dict()`/`message_from_dict()` round-trip.
- `ExecType` covers New 0, PartialFill 1, Fill 2 (both FIX 4.2), Canceled 4, Replaced 5, PendingCancel 6, Rejected 8, PendingNew A, Expired C, Restated D, PendingReplace E, Trade F, TradeCorrect G, TradeCancel H, OrderStatus I. 1, 2 and F are all treated as trades; a FIX 4.2 `1`/`2` must agree with the outcome (partial vs filled). DoneForDay, Stopped, Suspended and Calculated have no edges, so they are rejected.
- `OrderCancelReject` (35=9) ends a pending cancel or replace.

## State machine (`src/oms/state_machine.py`)
- `TRANSITIONS[OrdStatus][event] -> frozenset[OrdStatus]` is the explicit table: 9 states and 69 edges (`transition_triples()`). The FIX 4.4 Pending New acknowledgement (ExecType A, OrdStatus A) while the order is PendingNew is a self-edge: status, quantities and AvgPx must match the pending state and nothing changes. `event` is an `ExecType` (trades normalized to `F`) or `CANCEL_REJECT`. Anything not in the table is illegal.
- `transition(state, msg) -> Applied | Rejected` is pure. Checks run in this order:
  1. Routing: instrument, side and ClOrdID must match; a replace must cite the live id and a fresh one.
  2. The table edge must exist.
  3. Quantity rules: LastQty > 0, no overfill, ExecRefID must point at a live fill, a new OrderQty must be ≥ CumQty.
  4. The resulting OrdStatus is computed by `expected_status`. It must be in the table's allowed set and must equal the report's OrdStatus.
  5. OrderQty, CumQty, LeavesQty and AvgPx must equal the recomputed values.
  6. `check_invariants` and `check_step` run on the candidate state (defence in depth).

  A rejection returns a `RejectReason` and leaves the state unchanged.
- `OrderStateMachine.apply(msg) -> Applied | Duplicate | Rejected` adds de-duplication. The key is the ExecID, or `35=9:<request ClOrdID>` for a cancel reject. A repeated key is a no-op `Duplicate(identical=...)`. Status answers (ExecType I) are never de-duplicated and never change state. A rejected report does not use up its ExecID.
- Invariants (`check_invariants`):
  - Non-terminal: CumQty + LeavesQty = OrderQty.
  - Terminal (Filled, Canceled, Rejected, Expired): LeavesQty = 0 and CumQty ≤ OrderQty. Filled means CumQty = OrderQty.
  - CumQty = Σ live fills, and AvgPx = qty-weighted mean of live fills.
  - Per-status consistency: New, PendingNew and Rejected have CumQty 0; PartiallyFilled has 0 < CumQty < OrderQty.

  Step rules (`check_step`): CumQty only falls on G/H; OrderQty only changes on Replaced/Restated; a terminal state is left only by G/H from Filled (a reopen).
- `OrderBook(auto_create=False)` routes messages by ClOrdID, falling back to OrigClOrdID, and de-duplicates book-wide. `auto_create=True` builds an order from its first New/Rejected report (drop-copy rebuild).
- Simplifications:
  - Cancel requests keep the order's ClOrdID; only replaces change it. Cancel rejects carry a unique request id.
  - A fill before the New ack is illegal (the ack must be resent first).
  - Restated (D) may only change OrderQty/Price and keeps the order working.
  - Bust or correct on a Filled order reopens it (PartiallyFilled/New, leaves restored).
  - In a pending state, a fill keeps the pending status unless it completes the order (then Filled).

## Positions (`src/oms/position_keeper.py`)
`PositionKeeper.apply(FillDelta)` is the only mutator. Deltas come only from `Applied.deltas`: a trade gives `+fill`; a bust gives `-fill`; a correction gives `-old` then `+new`. A delta key already applied is ignored. Cash is `-signed_qty*px*multiplier`. All reads are copies.

## Audit (`src/oms/audit.py`)
- A record is `{seq, ts_ns, kind, payload, prev_hash, hash}`, with `hash = sha256(f"{seq}|{ts_ns}|{kind}|{canonical_json(payload)}|{prev_hash}")`. The genesis prev_hash is 64 zeros. Records are JSONL, append-only.
- Kinds and their required keys (`audit.REQUIRED`):

  | kind | required payload keys |
  |---|---|
  | `new_order` | `order` |
  | `cancel_request` | `cl_ord_id` |
  | `replace_request` | `cl_ord_id`, `new_cl_ord_id`, `qty`, `price` |
  | `status_query` | `cl_ord_id` (plus `root`) |
  | `report` | `message`, `outcome` (applied, duplicate or rejected), `reason` |
  | `risk_decision` | `cl_ord_id`, `check`, `limit_value`, `observed`, `decision` |
  | `kill` | `action`, `actor` (optional `cl_ord_ids`) |
  | `session_down` | `reason`, `unknown` |
  | `status_confirmed` | `cl_ord_id` |
  | `recovery_resolved` | `cl_ord_id`, `resolution` |

  Any other `[a-z_]+` kind is accepted without key checks.
- **The safety worker logs with `from src.oms import audit; audit.append(kind, payload)`.** This uses the process default log, which can be swapped with `audit.set_default_log(AuditLog(path))`.
- **Wired graph (INFRA-C-000003):** every safety component gets `WiredOms.audit_append` (a locked, payload-cleaning adapter over one `AuditLog`); the gateway's `risk_decision` payload (`risk_gateway.risk_decision_payload`) carries the `REQUIRED` keys above directly, with `limit_value`/`observed` = the binding (first failed) check's limit/value, or `{name: limit}`/`{name: value}` over every check when accepted. `WiredOms.cancel_all` writes the `kill` record. See `docs/infra/oms_wiring.md`.
- `verify(expected_head=None, expected_len=None) -> VerifyResult(ok, n_records, first_bad_seq, reason)` detects any edit, reorder, insertion, or deletion in the middle. A cut tail is detected only against an anchored head or length.
- `reconstruct(cl_ord_id)` returns every record about the order's replace chain. `replay.rebuild_order(records, cl_ord_id)` rebuilds the full `OrderState` from those records alone.

## Replay and recovery
- `replay.Oms(audit, multipliers)` combines the book, the position keeper and the audit log. Commands are `submit`, `request_cancel` and `request_replace`. All commands raise `RecoveryPending` while any order is unknown; inbound messages go through `on_report`.
- Rebuild paths:
  - `replay.replay_records(records)`: full-log replay.
  - `replay.restore(log)`: restart, continuing on the same log.
  - `replay.rebuild_from_drop_copy(msgs)`: rebuild from the drop copy alone.
  - `replay.replay_messages(orders, msgs)`.
- Venue side:
  - `replay.SimVenue` is an exchange model written independently of the state machine. It provides `accept/reject/fill/bust/correct/pending_cancel/cancel/reject_cancel/pending_replace/replace/expire/restate/status/resend_from/truth`. `drop_copy` carries the 35=8 and 35=9 messages.
  - `replay.drive(venue, orders, actions)` and `random_session(seed)` generate deterministic legal activity; `with_resends` injects PossDup duplicates.
  - **Request-level API (INFRA-C-000005):** `request_cancel(cl, mode)` and `request_replace(cl, new_cl, qty, px, mode)` are what an OMS *sends*; the venue's answer is chosen by `mode` (`replay.CANCEL_MODES`), so every pending edge of the table can be driven deterministically, including the race where a fill lands after the request went out:

    | mode | cancel request answers | replace request answers |
    |---|---|---|
    | `immediate` | Canceled (4) | Replaced (5) |
    | `pending` | PendingCancel (6), Canceled (4) | PendingReplace (E), Replaced (5) |
    | `reject` | PendingCancel (6), 35=9 (order keeps working) | PendingReplace (E), 35=9 (CxlRejResponseTo 2) |
    | `late_partial_fill` | PendingCancel (6), partial fill (F) on the old order, Canceled (4) with CumQty > 0 | PendingReplace (E), partial fill (F), then Replaced (5) if the requested qty still covers CumQty, else 35=9 |
    | `late_full_fill` | PendingCancel (6), fill (F) completing the order, 35=9 with OrdStatus Filled | PendingReplace (E), fill (F) completing the order, 35=9 with OrdStatus Filled |

    Deterministic edge cases: a request for a ClOrdID the venue has not acknowledged yet is **queued** and processed right after the New ack (`accept`); if that order is rejected the queued request is dropped and listed in `venue.refused`. A request on a finished order, a replace with a duplicate new ClOrdID or a qty below CumQty answers 35=9 at once. A cancel while another request is pending coalesces into one Canceled (in `reject` mode it is refused); a replace while a request is pending is refused (no message, `venue.refused`), because a 35=9 cannot be matched to one of two outstanding requests with the state machine's "cancel requests keep the ClOrdID" simplification.
  - **Golden streams:** `tests/fixtures/oms_core/cancel_replace_streams.json` holds 52 scenarios (every mode × new / partially filled / one-lot-left / market / chained, plus the queued, finished, duplicate-id, below-filled and refused cases): the exact messages, the edges traversed, the venue's final truth. `tests/fixtures/oms_core/legal_stream_digests.json` pins sha256 digests of 200 pre-existing `random_session` streams (40 seeds × 4 configurations + their truths) and of `golden_session.json`, recorded on the commit before this trial (4f122aa): `test_existing_golden_legal_streams_are_byte_identical` proves none of them changed. None of the primitives, `legal_ops`, `do`, `drive` or `random_session` were touched.
  - **Pending New ack (INFRA-C-000006):** `SimVenue(pending_new_ack=True)` (also `random_session(..., pending_new_ack=True)`) sends the FIX 4.4 Pending New ack (35=8 150=A 39=A, nothing filled) directly before the venue's first answer to a new order, the New (0) or the Rejected (8) ack. The default is off, so every golden stream above is byte-identical. The A acks take ExecIDs from their own series (`<prefix>A<k>`), do not advance the venue's main counter and are not counted in the `.r<n>` replace ids, so a flag-on stream with its A acks removed is the flag-off stream byte for byte. `tests/test_oms_golden_subsequence.py` proves this against the recorded fixtures: 160 `random_session` streams + 40 truth digests (`legal_stream_digests.json`), the 52 `cancel_replace_streams.json` scenarios and `golden_session.json` with A acks inserted, plus every seed of two 1000-example property tests. The flag-on streams are pinned as a second golden set (`legal_stream_digests_pending_new.json`). The C1/C2 property tests have flag-on versions in `test_oms_core_props.py` and `test_oms_core_cancel_replace.py`. The A ack uses the existing self-edge `PENDING_NEW -A-> PENDING_NEW`; no table change.
  - **State-machine edges used by the request paths (no table change: 54 keys / 69 edges before and after).** Cancel: `NEW|PF -6-> PENDING_CANCEL -4-> CANCELED`, `PENDING_CANCEL -F-> PENDING_CANCEL|FILLED` (late fill), `PENDING_CANCEL -35=9-> NEW|PF`, `FILLED -35=9-> FILLED` (too late), `CANCELED -35=9-> CANCELED` (finished), `NEW|PF -4-> CANCELED` (immediate). Replace: `NEW|PF -E-> PENDING_REPLACE -5-> NEW|PF|FILLED`, `PENDING_REPLACE -F-> PENDING_REPLACE|FILLED` (late fill), `PENDING_REPLACE -35=9-> NEW|PF`, `NEW|PF -5-> NEW|PF|FILLED` (immediate), `PENDING_REPLACE -4-> CANCELED` (cancel supersedes a pending replace). `test_edge_probe_request_paths_cover_every_request_edge` asserts the 26 request-reachable edges are all hit by the golden scenarios (30 of the 69 edges are hit in total, the rest being New/Reject acks, busts, corrections, restates, expiries and status answers already covered by `test_oms_core_transitions.py`).
- `recovery.recover(oms, venue, received_seq)` resolves unknown orders:
  1. Send a `status_query` for each unknown order.
  2. Match → confirmed.
  3. Mismatch → gap fill from `received_seq`, then query again.
  4. Venue says unknown and the OMS has the order PendingNew → resolved locally as Rejected.
  5. Anything else → unresolved, and trading stays blocked.

  Recovery never auto-resubmits. The gap fill also runs at the end, so busts on terminal orders are not lost.
- `recovery.SimSession` provides a droppable link: `submit(order, venue_action)`, `venue_do`, `disconnect(drain)`, `reconnect()`, `restart()`.

## Interface for the judge's C checks (all deterministic, no network, no data files)

| Item | Call | Pass condition |
|---|---|---|
| C1 | `from src.oms.state_machine import OrderBook, TRANSITIONS, transition, check_invariants, CANCEL_REJECT, normalize`; legal streams via `src.oms.replay.random_session(seed, n_orders, n_actions, reject_every) -> (orders, venue, msgs)` or `drive(SimVenue(), orders, [(i, op, x), ...])`, or the request API `venue.request_cancel(cl, mode)` / `venue.request_replace(cl, new_cl, qty, px, mode)` for `mode in replay.CANCEL_MODES`; feed `book.apply(msg)` after `book.add(order)` for each order. Illegal reports: the judge's own mutations or random `ExecutionReport`s. | Every legal message gives `Applied`, and the final `{root: state.summary()} == venue.truth().orders`. For every `Applied` r: `r.after.ord_status in TRANSITIONS[r.before.ord_status][key]`, where key is `normalize(msg.exec_type)` or `CANCEL_REJECT`; the report's 39/38/14/151 equal the new state; `check_invariants(r.after) == []`. For every `Rejected`: `book.states()` is unchanged. |
| C2 | Same streams; read `r.before` and `r.after` (`OrderState`: `order_qty, cum_qty, leaves_qty, avg_px, fills[(key, qty, px)]`, `ord_status`). | Non-terminal: cum + leaves == order_qty. Terminal: leaves == 0. cum never falls except on G/H. `avg_px` within 5e-11 of Σqty·px/Σqty over `fills`. |
| C3 | `orders, v, msgs = random_session(seed)`. Compare `replay_messages(orders, with_resends(msgs, seed, rate) + v.resend_from(0), audit=AuditLog()).snapshot()`, `replay_records(log.records()).snapshot()` and `rebuild_from_drop_copy(v.drop_copy).snapshot()` with `v.truth()`; also `fill_discrepancies(oms, v) -> (double, lost)`. | All snapshots equal `v.truth()` (positions, cash, orders, live fills); `(double, lost) == (0, 0)`. |
| C6 | `from src.oms.recovery import drill, SCENARIOS`; `drill(scenario, seed) -> DrillResult` for `scenario in ("disconnect", "restart", "reject_storm", "dup_fill_storm")`. For a judge-built log, use `query_before_action_violations(records) -> list[str]`. | `result.passed`, which means: `queried_before_action`, `status_queried >= unknown_orders`, lost and double orders and fills are all 0, `positions_match`, `unresolved == 0`, `audit_ok`. |
| C8 | `log = AuditLog(path)`; run any session with `Oms(log)`; add `audit.append("risk_decision", {..., "limit_value": v})` and `audit.append("kill", {...})`. Then `log.verify()`, `audit.verify_file(path, expected_head)`, `log.reconstruct(cl)` and `replay.rebuild_order(log.records(), cl)`. | `verify().ok` on the untouched log. After any edit, swap or deletion of a middle record, `ok` is False and `first_bad_seq` is set. `rebuild_order(...) == oms.state(cl)` for every order. `risk_decision` records carry `limit_value`. |
| C12 | `transition_triples()` lists every edge; `tests/test_oms_core_transitions.py::CASES` is the expect test per edge. Coverage command: `uv run pytest -q tests/test_oms_core_*.py --cov=src/oms --cov-branch` (state machine plus gateway; the gateway is in C-000002). | Every edge has an expect test; branch coverage of `src/oms/state_machine.py` is ≥ 0.95 (currently 100%; unchanged by INFRA-C-000005, which added `tests/test_oms_core_cancel_replace.py` next to it). |

## Evaluator items expected to move from NOT_IMPLEMENTED to PASS
The judge's C checks are stubs today. Once the judge writes them against the table above, the following are expected to PASS: C1, C2, C3, C6, C8, and the state-machine half of C12. C12 also needs the risk-gateway coverage from INFRA-C-000002.
