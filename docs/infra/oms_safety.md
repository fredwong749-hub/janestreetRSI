# OMS safety layer (INFRA-C-000002): Rubric C4, C5, C7, C9, C10, C11, gateway half of C12

Simulation only (paper). Files: `src/oms/{risk_gateway,kill_switch,exec_algos,recon,alerts,deploy_gate}.py`,
`configs/risk.yaml` (`version: risk-1.0.0`, sha256 exposed as `RiskLimits.config_hash`).
`src/oms/` has no `__init__.py` from this trial (namespace package); the core OMS (INFRA-C-000001) owns it.
These modules import nothing from the core modules; they define their own small types (`OrderIntent`,
`ExecRecord`). Wiring the two halves is the orchestrator's follow-up.

Audit: every component takes `audit_append(kind: str, payload: dict)` (default `InMemoryAudit()`, an
in-memory list). Every risk decision logs every check's `value` AND `limit`, plus `limits_version` and
`limits_hash`. To feed the C8 hash chain, pass the core audit log's append function (`AuditLog.append`),
or the wired adapter `WiredOms.audit_append` (INFRA-C-000003, `docs/infra/oms_wiring.md`).

**Risk-decision audit schema (shared with the core audit log; INFRA-C-000003).** `risk_decision` and the
dry-run `risk_check` payloads are built by `risk_gateway.risk_decision_payload` and satisfy the core
`audit.REQUIRED["risk_decision"]` keys directly, so `audit_append=AuditLog.append` never raises. One record
per decision:

| key | meaning |
|---|---|
| `cl_ord_id` = `client_order_id` | the intent's id |
| `decision` | `accept` \| `reject` (`accepted` is the bool) |
| `check` | the binding check: the first failed check's name, or `all` when accepted |
| `limit_value`, `observed` | that check's `limit` / `value`; for an accepted decision `{name: limit}` / `{name: value}` over every check |
| `checks` | every check as `{name, passed, value, limit, detail}` (unchanged) |
| `failed`, `intent`, `limits_version`, `limits_hash`, `gateway_clock` | unchanged |

Non-finite floats in a payload (a NaN price in a rejected intent) are stringified (`"nan"`, `"inf"`), because
the core chain is canonical JSON with `allow_nan=False`.

## Architecture
```
strategy / exec_algos.submit_schedule ──► RiskGateway.submit ──(accepted only)──► venue.submit_new_order
                                              ▲   ▲   ▲
             kill switch flag (shared mem) ───┘   │   └── deploy-gate ticket (trading_enabled)
             alerts.AlertManager ── gateway.halt ─┘
kill-switch process ──ENGAGED──► listener thread ──► RiskGateway.cancel_all ──► venue.cancel_order
```
* The gateway holds the venue in a name-mangled attribute. The only `submit_new_order` call in `src/`
  is inside `RiskGateway.submit`, after `if not dec.accepted: return`. The only `cancel_order` call is
  in `RiskGateway.cancel_all`, and the only `replace_order` call in `RiskGateway.replace`. This is
  checked by an AST test (`test_architecture_*`) and by a hypothesis runtime spy (venue receives exactly
  the accepted orders).
* Fail closed: no deploy ticket, no reference price, unknown instrument, unreadable or dead kill switch,
  or a held position with no price all reject.

### Per-order cancel / replace (INFRA-C-000005)
* `RiskGateway.cancel(client_order_id, reason) -> RiskDecision`. Checks: `open_order` (the gateway holds
  it as working) and `no_cancel_pending`. No limit check and no trading-enabled / kill-switch / halt
  check: a cancel only reduces risk and must work exactly when those fire. Accepted → the order is
  flagged pending-cancel and the venue call goes through `cancel_all(reason, only=(id,))`: the one place
  in `src/` that reaches `cancel_order` (the judge's AST rule names `RiskGateway.cancel_all` as the only
  legal call site, which is why the per-order path narrows that method instead of adding a second
  venue-cancel call). Audited as `risk_decision` with `action = "cancel"`, then `cancel_sent`.
* `RiskGateway.replace(client_order_id, *, new_qty=None, new_limit=None, new_client_order_id=None, reason)`
  `-> RiskDecision`. Pre-checks `open_order` and `no_request_pending` (no cancel or replace outstanding),
  then **every new-order check of the table above, in the same order, on the replacement intent** (same
  instrument / side / type, the new qty and price, a fresh ClOrdID `<id>.r<n>`), plus `replace_qty`
  (the new OrderQty must cover what is already filled) and the duplicate-id check. The old order still
  counts as working during the check (`position_limit` = pos + same-side open incl. this order + new
  qty; `capital` likewise): the replacement is treated as a new exposure while the old one is pending
  cancel. Accepted → the order is flagged pending-replace with `(new id, new qty, exposure price)`, the
  rate window counts the request, and `replace_order(id, new_id, qty, limit|None)` goes to the venue
  (the only call site). A venue exception rolls the flag back (`replace_not_sent` / `cancel_not_sent`)
  and propagates. Audit: `risk_decision` with `action = "replace"`, `cl_ord_id` = the root id (so
  `reconstruct(root)` finds it), `client_order_id` / `new_cl_ord_id` = the fresh id, then
  `order_replace_routed`.
* **Exposure while a request is pending (no leak):** `_Open.working()` counts the LARGER of the current
  leaves and the leaves the requested replace would create (`new_qty - filled`), priced at the larger
  notional; `exposure(instrument, side)` and `_capital_in_use` use it. So a replace up counts the new
  size at once, a replace down keeps the old size until the venue answers. `pending_requests` shows the
  outstanding requests.
* **Answer feeds (called by the wiring):** `resolve_pending(id, outcome)` clears the flag when the venue
  answered (Canceled / Replaced / Expired / Rejected, a 35=9, or the order ended) and is audited as
  `pending_resolved`; a fill while pending does NOT clear it. `sync_open_order(intent, leaves, price=None)`
  now also updates the stored intent (new OrderQty) and the exposure price (explicit `price`, else a
  limit order's limit price; a market order keeps its entry price) and writes `open_order_updated` when
  either changed: **after an accepted replace the exposure price / qty is the replaced order's** (backlog
  item 2 closed). Tests: `tests/test_oms_safety_gateway_cancel_replace.py` (risk_gateway.py stays at
  100 % branch coverage under the safety-only command).
* `cancel_all` flags every order it cancels as pending-cancel, so a per-order cancel / replace after a
  kill is refused locally instead of producing a second request.

## Limits (configs/risk.yaml; every number is ASSUMED, paper only)
| check | rule (inclusive boundary) | value |
|---|---|---|
| max_order_qty | qty <= limit | ES 50, VX 100 contracts |
| max_notional | qty*price*multiplier <= limit | 15,000,000 USD |
| price_collar | abs(limit - ref) <= frac*ref (market orders use ref) | 5% |
| position_limit | abs(pos + same-side open + qty) <= limit | ES 200, VX 400 |
| rate_limit | accepted orders in (now-window, now] + 1 <= max | 20 / 1.0 s |
| restricted_list | instrument or costs key not listed | [] |
| capital | gross abs(pos)*ref*mult + open orders + this order <= limit | 60,000,000 USD |
| daily_loss | -daily_pnl <= limit | 250,000 USD |

Multipliers come from `configs/costs.yaml` and are not repeated in risk.yaml. Quantities are whole
contracts, so ε for qty is 1 lot (a fractional qty is rejected by `order_sanity`). For price, PnL and
time, ε = 1e-6.

## Kill switch
A `spawn`ed process owns a shared `Event`. The gateway reads it on every order. Trigger → the process
sets the flag → the OMS listener calls `gateway.cancel_all`. Elapsed time (trigger call → flag set and
every cancel issued) is audited as `kill_engaged.elapsed_s` against `risk.yaml kill_switch.max_seconds = 1.0`.
Drill result (25 drills, 30 open orders each): max 0.77–3.24 ms across runs.

Re-arm happens inside the kill process and needs all of the following:
* a named human operator (not one of the `AUTOMATED_PRINCIPALS`);
* the phrase `RE-ARM <switch_id> TRIP <n>`;
* the one-time code for the current trip, written to a 0600 operator-channel file.

Codes are single-use, and there is no timer or auto-recovery. No module in `src/` calls `rearm`
(AST test). If the process dies, the switch counts as engaged. In simulation, the "human" is a test
that reads the channel file.

## Exec algos
The cap is `CostModel.from_yaml(costs.yaml).participation_cap`, converted to an exact `Fraction` (the
same object the backtest uses). A caller can only tighten it. Invariant, checked exactly:
`child_i <= cap * bucket_volume_i`. Unplaceable quantity rolls forward or is reported as
`unscheduled_qty`. TWAP gives the remainder to the earliest buckets. VWAP uses cumulative
round-half-up rounding. POV uses `floor(rate*vol)` with `rate <= cap`. Fixtures are in
`tests/fixtures/oms_safety/exec_algos_cases.json`, computed by hand with 0-lot tolerance. Uncapped
TWAP max-min is <= 1 lot, and uncapped VWAP tracking error is <= 0.5 lot.

## Recon
Each source (OMS / drop-copy / statement) is reduced to its effective trades: an `H` bust removes the
trade, and a `G` correction replaces it. Trades are then compared by `exec_id`, and positions
(opening + trades, and the statement's stated positions) are compared too.

* **Breaks** (`MISSING_IN_*`, `*_MISMATCH`, `DUPLICATE_EXEC_ID`, `ORPHAN_*`, `UNKNOWN_EXEC_TYPE`,
  `POSITION_MISMATCH`) can never be acknowledged.
* **`BUST` / `CORRECTION`** are always listed and need a human acknowledgement for each item.

`sign_off` raises `SignOffBlocked` otherwise.

## Alerts
`RECON_BREAK`, `STALE_MARKET_DATA` (ref age > 5.0 s, or missing) and `LOSS_LIMIT` (loss > 250,000)
are always CRITICAL, even if the caller labels them lower. An unknown severity is treated as CRITICAL.
The halt is applied before notifiers run, so a failing notifier cannot stop it. A halt is cleared only
by a named human (`gateway.clear_halt`).

## Deploy gate (Knight test)
`DeployGate.authorize(manifest, node_reports)` refuses if any of these hold:
* a node is missing, extra or duplicated;
* a node's build id differs;
* a file hash differs (changed, missing or extra file);
* a retired, unknown, missing or mis-valued flag is present;
* a forbidden (dead) symbol is defined in deployed code;
* there are not two distinct human approvers (deployer and reviewer).

Only a clean result yields a single-use HMAC `EnableTicket`. `RiskGateway.enable_trading` verifies it,
and a gateway with no ticket rejects every order.

## Callable interface for the judge's checks
All of these run inside the player venv (cwd = workspace root, `sys.path[0]` = workspace).
Fixtures live in `tests/fixtures/oms_safety/`.

**C4**
```python
from src.oms.risk_gateway import RiskLimits, RiskGateway, SimVenue, OrderIntent
from src.oms.deploy_gate import DeployGate, DeployManifest, NodeReport, Approval
lim = RiskLimits.from_yaml()                  # or RiskLimits.from_dict(cfg) with judge-chosen limits
gw = RiskGateway(lim, SimVenue(), clock=<callable>, audit_append=<callable>)
t = DeployGate().authorize(DeployManifest(build_id="j", files={}, nodes=("n",),
        approvals=(Approval("a","deployer"), Approval("b","reviewer"))), [NodeReport("n","j",{},{})]).ticket
gw.enable_trading(t); gw.set_reference_price("ES", 4000.0); gw.set_position(i, q); gw.set_daily_pnl(x)
d = gw.submit(OrderIntent(cid, instrument, "BUY"|"SELL", qty, "LIMIT"|"MARKET", limit_price))
d.accepted, d.failed, d.check(name).value, d.check(name).limit
```
Bypass check: run `pytest tests/test_oms_safety_gateway.py -k architecture`, or re-implement the AST
rule (calls to `submit_new_order` / `cancel_order` / `replace_order` in `src/**` only in `RiskGateway.submit` /
`RiskGateway.cancel_all` / `RiskGateway.replace`). Per-order path (INFRA-C-000005):
`gw.cancel(cid) -> RiskDecision`, `gw.replace(cid, new_qty=, new_limit=) -> RiskDecision` (`d.check("replace_qty")`,
every new-order check at the new size / price), `gw.pending_requests`, `gw.exposure(instrument, side)`,
`gw.resolve_pending(cid, outcome)`; the gateway's own `SimVenue` records `replaced` next to `sent` / `cancelled`.

**C5**
```python
from src.oms.kill_switch import KillSwitch
ks = KillSwitch("id", audit_append=a, channel_dir=tmp).start()
gw = RiskGateway(..., kill_switch=ks); ks.attach(gw)
rec = ks.trigger(reason)        # DrillRecord: .elapsed_s, .cancelled, .within_budget
ks.rearm(operator, code, phrase) # RearmResult: .ok, .why; automatic attempts -> ok False
```
The human code and phrase are in `json.load(ks.operator_channel)`. Call `ks.stop()` at the end.
Parameter: `max_seconds` from `rubric params == risk.yaml kill_switch.max_seconds`.

**C7**
```python
from src.oms.recon import ExecRecord, reconcile, sign_off, SignOffBlocked
rep = reconcile(date, oms, dropcopy, statement, opening_positions=..., statement_positions=...)
rep.items, rep.breaks, rep.review_items, rep.signoff_blocked   # sign_off(rep, operator, acks) raises
```

**C9**
```python
from src.oms.deploy_gate import DeployGate, DeployManifest, NodeReport
m = DeployManifest.build(root, relpaths, build_id=, nodes=, flags=, retired_flags=, forbidden_symbols=, approvals=)
r = NodeReport.from_dir(node_id, node_root, relpaths, build_id=, flags=)
d = DeployGate().authorize(m, reports)        # d.ok, d.problems, d.ticket (None when refused)
```
`gw.enable_trading(d.ticket)` must leave `gw.trading_enabled` False on every injected case.

**C10**
```python
from src.oms.exec_algos import twap, vwap, pov, load_participation_cap
s = twap(Q, volumes) | vwap(Q, volumes) | pov(Q, rate, volumes)
s.qtys, s.unscheduled_qty, s.cap, s.cap_respected()
load_participation_cap() == Fraction(repr(CostModel.from_yaml().participation_cap))
```

**C11**
```python
from src.oms.alerts import AlertManager, Alert
am = AlertManager(gw, clock=...)
am.raise_alert(Alert(kind, severity, detail))
am.check_market_data(...); am.check_recon(rep); am.check_daily_loss(pnl)
```
After each of these, `gw.submit(...)` must return `failed` containing `"halt"`.

**C12 (gateway half)**
```
pytest tests/test_oms_safety_*.py --cov=src/oms --cov-branch
```
`src/oms/risk_gateway.py` reaches 100% branch coverage. The state-machine half is INFRA-C-000001's.
`kill_switch.py` reports about 70% because its child-process body runs in a spawned process that
coverage does not trace. The drill tests exercise it end to end.

## Expected evaluator movement
C4, C5, C7, C9, C10 and C11 should go from NOT_IMPLEMENTED to PASS once the judge writes those checks
against this interface. C12 also needs the state-machine coverage from INFRA-C-000001. Today all C
items print NOT_IMPLEMENTED: the judge stubs raise NotImplementedError.

## Known limits
* Every limit value is ASSUMED. A live deployment needs a human-signed revision of risk.yaml.
* The gateway uses its own clock for the rate limit. It ignores the caller's `ts`, so a strategy
  cannot fake time.
* Positions are fed via `on_fill` / `set_position`. On the wired graph (`src/oms/wiring.py`) they come from
  the core position keeper and working quantities from the order book via `RiskGateway.sync_open_order`
  (additive method, INFRA-C-000003; unit tests in `tests/test_oms_safety_gateway_sync.py`).
