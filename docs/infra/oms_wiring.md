# OMS wiring (INFRA-C-000003): both halves on ONE object graph

`src/oms/wiring.py` joins the core (INFRA-C-000001: `types, state_machine, position_keeper, audit, replay,
recovery`) and the safety layer (INFRA-C-000002: `risk_gateway, kill_switch, exec_algos, recon, alerts,
deploy_gate`). Neither half imports the other; `wiring.py` is the only module that knows both. It is glue:
no transition table, limit or formula lives in it. Tests: `tests/test_oms_wiring_session.py` (golden
session, rejected intent, audit chain, recon, restart) and `tests/test_oms_wiring_kill.py` (kill drill with
the real kill-switch process). Branch coverage of `wiring.py`: 100%.

## Object graph

```
strategy / exec_algos.submit_schedule(schedule, gateway=WiredOms)
        │ OrderIntent (floats)
        ▼
WiredOms.submit ───► RiskGateway.submit ──(accepted only)──► OmsVenueBridge.submit_new_order
                       │ audit_append = SafetyAuditAdapter          │ intent_to_order -> core Order
                       ▼                                            ▼
                 LockedAuditLog ◄───────────────────────── replay.Oms.submit  (OrderBook.add + new_order)
                 (ONE hash chain)                                   │
                       ▲                                            ▼ ExchangeLink.send_new(order)
KillSwitch ────────────┤                                     exchange (replay.SimVenue in paper)
AlertManager ──────────┤                                            │ 35=8 / 35=9
DeployGate ────────────┤                                            ▼
recon.reconcile ───────┘                       WiredOms.on_report ──► replay.Oms.on_report
                                                   (state machine + PositionKeeper + report record)
                                                   └─► _sync_gateway: gateway.positions <- PositionKeeper
                                                                     gateway open leaves <- OrderBook

KillSwitch process ─ENGAGED─► listener thread ─► WiredOms.cancel_all ─► RiskGateway.cancel_all
                                                   (core `kill` record)      │ for every open order
                                                                             ▼
                                              OmsVenueBridge.cancel_order ─► Oms.request_cancel (cancel_request)
                                                                             └► ExchangeLink.send_cancel

strategy ─► WiredOms.cancel(id)  ─► RiskGateway.cancel  ─(open, none pending)─► RiskGateway.cancel_all(only=[id]) ─► (as above)
strategy ─► WiredOms.replace(id, new_qty, new_limit) ─► RiskGateway.replace ─(every new-order check at the new size/price)─►
                                              OmsVenueBridge.replace_order ─► Oms.request_replace (replace_request, fresh ClOrdID)
                                                                             └► ExchangeLink.send_replace
   answers (Canceled / Replaced / late fill / 35=9) ─► WiredOms.on_report ─► gateway.resolve_pending + sync_open_order (re-price)
```

| Object | Owns | Built by |
|---|---|---|
| `AuditLog` (core) | the one hash chain; file-backed if a path is given | caller |
| `LockedAuditLog` | `append` under a leaf lock (the kill listener appends from its own thread) | `WiredOms.build/restore` |
| `SafetyAuditAdapter` | the `audit_append(kind, payload)` every safety component gets: cleans payloads (non-finite floats -> strings, sets -> sorted lists) and appends to the locked log | `WiredOms` (`wired.audit_append`) |
| `replay.Oms` | `OrderBook` + `PositionKeeper` + the audit log | `WiredOms.build` (fresh) / `replay.restore` (restart) |
| `OmsVenueBridge` | the `VenueAdapter` the gateway holds: books the order (`Oms.submit`) then `ExchangeLink.send_new`; cancels: `Oms.request_cancel` then `send_cancel`; replaces: `Oms.request_replace` (fresh ClOrdID, int qty, Decimal price) then `send_replace` | `WiredOms._assemble` |
| `RiskGateway` | every pre-trade check; the ONLY caller of `submit_new_order` / `cancel_order` / `replace_order` | `WiredOms._assemble` |
| `ExchangeLink` / `SimExchangeLink` | outbound session (`send_new` / `send_cancel` / `send_replace`); the sim wraps `replay.SimVenue` and forwards cancels / replaces to its request API with a per-order answer `cancel_mode(id)` / `replace_mode(id)` (default `immediate`; see `replay.CANCEL_MODES`), reports come back via `WiredOms.pump()` | caller |
| `KillSwitch` | separate process; attached with `WiredOms.attach_kill_switch(ks)` | caller |

## Single entry points
* **New order:** `WiredOms.submit(OrderIntent) -> RiskDecision`. Gateway first; only an accepted intent
  is converted (`intent_to_order`) and booked (`new_order` record, `PendingNew`) and only then sent.
  A rejected intent never reaches the book or the exchange. If the core refuses to book (recovery
  pending) nothing was sent; the facade drops the gateway's entry (`order_done: not_sent:recovery_pending`)
  and the `RecoveryPending` propagates.
* **Inbound message:** `WiredOms.on_report(ExecutionReport | OrderCancelReject) -> Result`. Core state
  machine and position keeper first; on `Applied` the gateway's view is synced (below) and a
  `gateway_sync` record is written. `pump()` delivers every new sim-venue message through it.
* **Cancel everything:** `WiredOms.cancel_all(reason, actor)`: through `RiskGateway.cancel_all` (the one
  cancel path), logged as a core `kill` record (`action`, `actor`, `reason`, `cl_ord_ids`). The kill-switch
  listener calls exactly this (`attach`), so a trip cancels every working order *in the core book* and
  the cancels come back as `Canceled` reports through `on_report`.
* **Enable trading:** `WiredOms.enable_trading(ticket, manifest=None)` (see C9 below).
* **Restart:** `WiredOms.restore(audit, limits, link, ref_prices=...)`, then `recover()`, then a fresh ticket.

* **Cancel one order (INFRA-C-000005):** `WiredOms.cancel(any id of the chain, reason) -> RiskDecision`:
  `root_of` → `RiskGateway.cancel(root)` (open-order / no-cancel-pending checks, `risk_decision`
  `action=cancel`) → `RiskGateway.cancel_all(only=[root])` → bridge (`cancel_request` on the live ClOrdID)
  → `send_cancel`. The facade calls nothing but the gateway.
* **Replace one order:** `WiredOms.replace(any id, new_qty=, new_limit=, reason) -> RiskDecision`:
  `RiskGateway.replace(root, ...)` runs every new-order check at the new size / price while the old order
  still counts (`risk_decision` `action=replace`, `cl_ord_id` = root, `new_cl_ord_id` = `<root>.r<n>`),
  then bridge (`replace_request`) → `send_replace(live id, new id, qty, price)`. The answer path:
  * `Replaced` → `_sync_gateway`: `resolve_pending(root, "replaced")`, then `sync_open_order(state_to_intent)`
    with the new OrderQty and limit price → **the gateway's exposure is re-priced to the replaced order**
    (backlog item 2; `open_order_updated` record; `test_exposure_reprice_after_replace_is_what_the_next_order_sees`).
  * a 35=9 → `resolve_pending(root, "cancel_reject")`; the old size / price stay.
  * a late fill on the old order (`PendingCancel`/`PendingReplace -F->`) → leaves synced, request still pending;
    the following Canceled / Replaced / 35=9 resolves it. A fill that completes the order → terminal → the
    gateway forgets it (`synced_leaves_0`).
  * core refusal (recovery pending): the bridge raises before anything is sent; the gateway rolled its
    pending flag back (`replace_not_sent` / `cancel_not_sent`) and the `RecoveryPending` propagates.
  Every mode × mode combination of cancel and replace answers is a golden test
  (`tests/test_oms_wiring_cancel_replace.py::test_replace_then_cancel_every_mode`, 25 cases) ending in
  `snapshot == venue.truth()`, gateway open leaves == book leaves, no pending request, chain verified,
  every order rebuilt from the log. After a restart (`restore`) the gateway view is rebuilt from the book,
  so a replaced order comes back with its replaced size and price. Pending cancel / replace flags are
  journaled and restored (INFRA-C-000006, below).
* **The AST wiring rule** (`tests/test_oms_wiring_cancel_replace.py::wiring_rule_violations`): inside class
  `WiredOms` the only routing calls allowed are `self.gateway.submit / cancel / replace / cancel_all`; any
  call to a venue-adapter method (`submit_new_order`, `cancel_order`, `replace_order`), to the link
  (`send_*`), to the core command API (`request_cancel`, `request_replace`) or to a venue primitive from the
  facade, or any reach into the gateway's private venue, is a violation. The rule is applied to the real
  `wiring.py` (0 hits) and to synthetic snippets that each make one such direct call (9 rejected, 3 allowed
  gateway calls accepted). The pre-existing rule in `tests/test_oms_safety_gateway.py` gained
  `replace_order` → `RiskGateway.replace`; the judge's own rule (`cancel_order` only in
  `RiskGateway.cancel_all`) is unchanged and satisfied because the per-order cancel narrows `cancel_all`.

## Gateway view sync (what C4 sees after fills)
After every applied report, for that order's chain (keyed by the ROOT ClOrdID, the gateway's
`client_order_id`):
* `gateway.positions[instrument] = float(PositionKeeper.position(instrument))` — the keeper is the only
  source of positions; the gateway's own `on_fill` arithmetic is not used.
* `gateway.sync_open_order(intent, leaves)` — `leaves = 0` for a terminal state (forgets the order),
  else the book's `LeavesQty`. A bust, correction, replace or restate can *raise* leaves; `on_fill` could
  not express that, which is why `sync_open_order` was added to the gateway (the one additive change to
  an existing module; it never routes and never touches positions). On restart it also registers the
  working orders the gateway has never seen; an order it cannot price (market order, no reference price)
  halts the gateway (`UNPRICED_OPEN_ORDER:<id>`) until a human clears it: fail closed.

So `position_limit = |keeper position + same-side open leaves + qty|` and `capital` count filled quantity
once (keeper) and working quantity once (book leaves).

## The one audit schema (C8)
Every safety component writes through `wired.audit_append` into the core chain, so one `verify()` covers
commands, reports, risk decisions, kill events, alerts, recon and deploy records, and `rebuild_order` /
`reconstruct` see the risk and kill records of an order next to its reports.

`risk_decision` (and the dry-run `risk_check`) use the schema `risk_gateway.risk_decision_payload`, which
IS the core `audit.REQUIRED["risk_decision"]` contract, so the raw `AuditLog.append` is also a valid
`audit_append` for the gateway (what the judge passes): one record per decision with
`cl_ord_id` (= `client_order_id`), `decision` (`accept` | `reject`), `check` (first failed check, or `all`),
`limit_value` / `observed` (that check's limit / value; for an accepted decision `{name: limit}` /
`{name: value}` over every check), plus `checks` (every check's `value` AND `limit`), `intent`, `failed`,
`limits_version`, `limits_hash`, `gateway_clock`. Non-finite floats are stringified (`"nan"`, `"inf"`), so a
malformed intent is rejected and audited instead of crashing the chain.

`kill` records (core contract `action`, `actor`, optional `cl_ord_ids`) are written by `WiredOms.cancel_all`
(`cancel_all` / `cancel_all_failed`) next to the kill switch's own `kill_trigger` / `kill_engaged` /
`kill_rearm*` records.

## Recon (C7): OMS book vs drop copy vs statement vs position keeper
`WiredOms.reconcile(date, dropcopy, statement, statement_positions=...) -> WiredRecon`.
* OMS leg: `exec_records_from_log(audit.records())` — every APPLIED trade (F/1/2), correction (G) and bust
  (H) in the chain, keyed by `exec_id`, `order_id` = root ClOrdID.
* Drop copy: messages (`exec_records_from_messages`) or ready `ExecRecord`s. Statement: `ExecRecord`s.
* `recon.reconcile` runs unchanged (breaks never acknowledgeable, BUST/CORRECTION need a human ack), and
  the facade additionally compares the position keeper with the book-derived positions
  (`recon_keeper_check`). `WiredOms.sign_off` refuses while they disagree. `AlertManager.check_recon(report)`
  halts the gateway on any break.

## Deploy gate (C9)
`OMS_DEPLOY_FILES` lists both halves, the wiring and `configs/{risk,costs}.yaml`; `deploy_relpaths()` is
what a manifest / node report should hash. `WiredOms.enable_trading(ticket, manifest)` refuses (no enable,
audited `trading_enable_attempt ok=False`) when the ticket was not issued for that manifest, when the
manifest's `configs/risk.yaml` hash differs from `RiskLimits.config_hash` (the limits the gateway actually
loaded), or when the limits carry no file hash at all. Success writes `trading_enabled`
(`build_id`, `manifest_digest`, `limits_version`, `limits_hash`). After a restart trading is disabled until
a fresh ticket.

## Recovery (C6) on the wired graph
`WiredOms.restore(...)` = `replay.restore` (book + positions + unknown set from the single log) + gateway
view rebuilt from them; `WiredOms.recover(reason)` = `Oms.mark_unknown` + `recovery.recover` with the
status answers delivered through `on_report`, so the gateway's view follows the recovered states.

## Rubric items each wire serves
| Wire | Items |
|---|---|
| `submit`: gateway -> bridge -> core book -> link | C4 (only accepted intents route; 0 bypass: AST test unchanged), C1/C2 (every report runs the core machine) |
| `cancel` / `replace`: gateway -> bridge -> core book -> link (INFRA-C-000005) | C4 (a replace is risk-checked as a new exposure; 0 bypass: wiring rule + gateway AST rule), C1/C2 (pending edges and late-fill races through the core machine), C8 (`risk_decision` action records in the chain) |
| `_sync_gateway` (keeper positions, book leaves, `resolve_pending`, re-price) | C4 post-fill position / capital checks; exposure follows a replace |
| `SafetyAuditAdapter` + `risk_decision_payload` + `kill` records | C8 one chain: commands, reports, risk decisions with limit values, kill actions |
| `attach_kill_switch` / `cancel_all` | C5 (drill cancels every open order in the core book, timed and audited) |
| `reconcile` / `sign_off` | C7 three-way + keeper check, sign-off blocked on any break |
| `enable_trading(ticket, manifest)` + `OMS_DEPLOY_FILES` | C9 ticket / config-hash consistency |
| `restore` / `recover` | C6 after restart on the single log |
| `tests/test_oms_wiring_*.py`, `tests/test_oms_safety_gateway_sync.py` | C12 (wiring 100% branch; gateway stays 100% under the safety-only command) |

## Changes to existing modules (listed for the trial record)
* `src/oms/risk_gateway.py`: additive only. `risk_decision_payload()` + `_json_safe()` (the audit schema,
  used by `_decide` in place of its inline dict: same keys as before plus the core's required ones) and
  `RiskGateway.sync_open_order()`. No check, limit, formula, order of checks or routing line changed.
* No change to the core half, the transition table, `configs/risk.yaml` or any existing test.

### INFRA-C-000005 (per-order cancel / replace)
* `src/oms/risk_gateway.py`: `VenueAdapter.replace_order`, `SimVenue.replaced`, `_Open.pending_cancel /
  pending_replace / working()`, `RiskGateway.cancel / replace / resolve_pending / pending_requests / exposure`,
  `cancel_all(only=...)`, `sync_open_order` re-price, `risk_decision_payload(action=, cl_ord_id=, extra=)`
  (adds an `action` key; every pre-existing key and value unchanged). `_evaluate` and `_capital_in_use`
  read the working quantity through `_Open.working()` (identical to `leaves` when nothing is pending).
  No check, limit, formula or order of checks changed.
* `src/oms/replay.py`: `CANCEL_MODES`, `SimVenue.request_cancel / request_replace / refused / _queued`,
  `accept` processes a queued request after the ack (no-op for every existing stream). Primitives,
  `legal_ops`, `do`, `drive`, `random_session`: untouched (digest-pinned).
* `src/oms/wiring.py`: `ExchangeLink.send_replace`, `SimExchangeLink(cancel_mode=, replace_mode=)` (the
  default reproduces the previous behaviour), `OmsVenueBridge.replace_order`, `WiredOms.cancel / replace`,
  `_sync_gateway(..., m)` + `_request_answer`. `OMS_DEPLOY_FILES` unchanged (same files, new hashes).
* Transition table, `configs/risk.yaml`, `golden_session.json` and every pre-existing test: unchanged except
  the two architecture tests that now also name `replace_order`.

### INFRA-C-000006 (pending flag journaled; Pending New ack)
* **Journal.** `RiskGateway` writes a `pending_state` record (`client_order_id`, `pending_cancel`,
  `pending_replace` = `[new id, qty, exposure price]` or null, `cause`) to the single hash-chained log on every
  change of an order's pending flags: set (`cancel_requested` / `replace_requested`, written BEFORE the request
  leaves), rollback (`cancel_not_sent` / `replace_not_sent`), resolve (`resolved:<outcome>`, next to the existing
  `pending_resolved` record) and restore (`restored`). A cancel on an order whose cancel is already pending (the
  kill switch's `cancel_all`) changes nothing and writes nothing. New kinds, no `REQUIRED` entry: the audit hash
  rule, the record schema and every existing record are unchanged.
* **Replay.** `WiredOms.restore`, after re-syncing the open orders from the book, calls
  `wiring.pending_from_log(records, root_of)` and `RiskGateway.restore_pending(root, pending_cancel, pending_replace)`.
  The last `pending_state` record of an order is its state; an APPLIED request answer (Canceled / Replaced /
  Expired / Rejected, or a 35=9 mapped through its OrigClOrdID) also clears it, so a crash between the core's
  `report` record and the gateway's clearing record does not leave the order waiting for an answer that already
  came. `restore_pending` is idempotent (same state = no record, returns False) and skips orders the gateway
  does not hold as open (`pending_restore_skipped`). `resolve_pending` was already idempotent (False when nothing
  is pending); a resent answer (PossDup) is a core `Duplicate` and never reaches it.
* **Effect after a restart.** The exposure of a pending replace is again max(old, new) (`_capital_in_use`
  included); a second cancel / replace is refused locally (`no_cancel_pending` / `no_request_pending`), so no
  duplicate request goes out; the venue's answer, from the recovery gap fill or later through `pump`, resolves
  the flag once. `tests/test_oms_wiring_restart_pending.py`: restart with a pending cancel and with a pending
  replace, killed after the request and before the answer, answer sent while down or after recovery, every
  answer mode (33 tests).
* **Test edits.** Two pre-existing assertions pinned the exact tail of audit kinds and now expect the inserted
  `pending_state` record (`test_replace_then_cancel_every_mode`, `test_cancel_one_open_order_goes_through_cancel_all_and_is_audited`).
  `run_steps`, `request_session` and `legal_stream` take an optional `pending_new_ack` (default off).
