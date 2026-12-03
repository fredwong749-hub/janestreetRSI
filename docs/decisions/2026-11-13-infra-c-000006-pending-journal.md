# ADR 2026-11-13: INFRA-C-000006, how the two OMS follow-ups are recorded

Context: INFRA-C-000005 left two items open: the venue never sent the Pending New ack (A), and the gateway's
pending cancel / replace flag was lost on restart.

Decisions (Implementer, task INFRA-C-000006, prereg seq 128):

1. **A acks get their own ExecID series** (`<prefix>A<k>`) and do not advance the venue's counter or the
   `.r<n>` replace-id count. So adding them is a pure insertion: the flag-on stream minus its A acks equals the
   flag-off stream byte for byte, which is what the subsequence proof checks against the recorded fixtures.
   With a shared counter, every later ExecID would shift and only a re-baseline could be shown, not a subsequence.
2. **The pending flag is journaled write-ahead.** `pending_state` is written when the flag is set, before the
   request leaves the gateway. Writing it after the send would leave the crash window this task is meant to close.
   Cost: two existing tests pinned the exact tail of audit kinds and were updated to expect the inserted record.
   No message schema, audit hash rule or state-machine edge changed.
3. **The journal records the full state, not deltas.** On every change it writes both flags, and on replay the
   last record wins, plus "an applied answer clears it". This mirrors what the gateway holds in memory, including
   the kill switch's cancel over a pending replace (both flags set).

Known limit: if the process dies after `pending_state` is written but before the request reaches the venue, the
restored flag waits for an answer that never comes. The gateway then fails closed: replace exposure stays
max(old, new), and a second per-order cancel or replace is refused. The kill switch's `cancel_all` still sends.
A human clears it with `resolve_pending`. Detecting a lost request would need venue-side request ids (out of scope).
