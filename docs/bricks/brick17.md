# Brick 17: Resource Exchange

**Wraps:** Brick 16 (subclasses TrustAwareEndpoint → TradingEndpoint)
**Wrapped by:** Brick 18 (Collective Response) — will read fee pool + trade log
**File:** `brick17_resource_exchange.py`
**Status:** ✅ 12 tests passing

### Purpose

Turn signaling into **trade**. Endpoints offer resources for other
resources; the substrate (fungus) carries the signals, gates the
delivery, and takes a fee.

Three couplings make the economy *emergent* rather than *designed*:

1. **Channel-encoded terms** — `trade:carbon:for:nitrogen` at magnitude
   `5.0` = "I offer 5 carbon, want 5 nitrogen (1:1)".  Trade **is** a
   signal; no side-channel.
2. **Trust-gated acceptance** — receiver filters by `min_trust` on the
   trade channel (Brick 16's trust model).  Trust must be built by
   consistent proposals first.
3. **Propagation-gated acceptance** — receiver only accepts proposals
   whose signal has **arrived at its roots**.  Brick 15's propagation
   speed now gates trade timing.

`TradeLedger` settles atomically — both reserves are updated together,
so no inconsistent state.  The substrate takes `fee_rate × amount`
from each side, pooled in `substrate_fee_pool` — the fungus is a
**stakeholder**, not just a conduit.

### Theoretical basis

**CMN as a market** — the paper (and the broader plant-internet
literature) describes exchanges as a three-way trade: "carbon–mineral
nutrient–defense signal" (Fricker-adjacent literature; biologically
real).  The fair-trade principle is explicit: each party benefits
or the trade doesn't happen.  Brick 17 implements this — settlement
checks *both* reserves before executing.

**Costly signaling begets credible reception** — Brick 14 made
emission costly; Brick 16 made reception trust-gated.  Brick 17
completes the loop: expensive + trusted = actionable.  A cheap
proposal from a low-trust sender dies at `evaluate_trades`.

### Interface

```python
class TradeLedger:
    def __init__(self, fee_rate=0.05)
    .register_endpoint(ep) -> None
    .register_proposal(proposer_id, give_r, want_r, amount, step,
                       expires_in=50) -> pid
    .find_pending(field, receiver_roots, step) -> list[proposal]
    .execute(pid, acceptor_ep, step) -> (ok, reason)
    # state:
    .proposals              # active
    .completed_trades       # history
    .substrate_fee_pool     # collected fees
    .endpoints              # endpoint registry

class TradingEndpoint(TrustAwareEndpoint):
    def __init__(..., trade_cost_per_unit=0.05, **kwargs)
    .emit(field, channel, amount) -> bool   # trade: channels cheaper
    .propose_trade(field, ledger, want_resource, amount, step,
                   expires_in=50) -> pid
    .evaluate_trades(field, ledger, step, min_trust=0.5) -> list[proposal]
    .accept_trade(field, ledger, pid, step) -> (ok, reason)
    # accounting:
    .trades_proposed, .trades_accepted
```

Design decisions

Decision Rationale
Trade signal = channel name + magnitude trade:{give}:for:{want} at magnitude amount. No side channel — trade is genuinely a signal
Broadcast, not addressed Real CMN signals broadcast; the fungus doesn't know who's listening. Any endpoint with resources + trust can accept
Trust on trade:{give}:for:{want} Fine-grained: trust is "reliability at this kind of trade", not "reliability in general". A sender can be trusted for carbon-for-nitrogen but not carbon-for-defense
find_pending checks signal arrival field.get_from(root, channel, proposer) > 0.01 at any root. Not a side lookup — the signal must be physically present
evaluate_trades observes first, filters second Trust update happens before trust check. A receiver that polls after signal arrival builds trust in the sender's trade channel — matches Brick 16's usage pattern
Ledger holds endpoint references execute(pid, acceptor, step) resolves the proposer via ledger.endpoints. No need for the acceptor to know the proposer
1:1 rate implicit Give amount == want amount. Simplification — species rate-locking is a future brick. Currently rate is a design constraint, not a parameter
Cheaper trade-channel emission Trade signals cost 0.05/unit (10× cheaper than default 0.5). A trade is a transaction — shouldn't cost more than the traded resource. This is a policy choice, not biology
Fee from each side Symmetric. fee = amount × fee_rate deducted from received resource. Each side pays on receipt; total fee into substrate_fee_pool = 2 × amount × fee_rate
reserve clamped to max(0, ...) Fee deduction can't push reserves negative even on tight budgets. Honest edge-case handling
expires_at = step + expires_in Proposals have a lifetime. Default 50 steps — long enough for signal propagation on most networks, short enough that stale proposals don't clutter the ledger
self_trade rejected explicitly Sanity — a proposer can't accept their own proposal. Prevents an "Alice pays Alice" arbitrage bug
Atomic settlement Both reserves updated in one method call. No partial state. If any check fails, nothing changes

Validation

Test Proves
test_ledger_registers_proposal Proposals get incrementing IDs, amounts stored
test_trade_requires_signal_arrival Coupling 3: B can't accept at step 1 (signal hasn't arrived); accepts at step 15 (signal has propagated)
test_trade_requires_trust Coupling 2: high min_trust blocks trade from an untrained sender
test_trust_builds_from_consistent_proposals 5 consistent proposals → trust > 0.85
test_trade_transfers_resources Coupling 1: both sides updated exactly, fee deducted correctly
test_fee_collected substrate_fee_pool == 0.5 after a 5.0-amount trade (2×0.25)
test_insufficient_resources_rejected acceptor_insufficient when reserves too low
test_self_trade_rejected self_trade when proposer accepts own
test_expired_proposal_rejected expired when past expires_at; ledger cleaned
test_emission_costs_carbon Trade emission deducts carbon (cost mechanism from Brick 14)
test_determinism Same setup + sequence → same outcome
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Trade is a signal. test_trade_requires_signal_arrival verifies
  that B cannot accept before the signal physically reaches B's roots.
  Without propagation (Brick 15), trade wouldn't happen at all.
· Trust is a precondition. test_trade_requires_trust shows a
  high threshold blocks trade. test_trust_builds_from_consistent_proposals
  shows 5 consistent proposals move trust from 0.5 to 0.87.
· Fee accounting is exact. test_fee_collected checks
  substrate_fee_pool == 0.5 — not "approximately". The formula
  2 × amount × fee_rate is verified.
· Settlement is atomic. All reserve checks happen before any
  mutation. If any fails, both reserves are untouched.
· Determinism. Replays produce identical outcomes.

Composition hooks

Downstream: Brick 18 (Collective Response) will read:

· ledger.substrate_fee_pool — accumulated fees signal "market activity"
· ledger.completed_trades — history for quorum detection
· Endpoint trade counts (trades_proposed, trades_accepted) — used
  for collective response thresholds

Upstream: TradingEndpoint consumes ProvenanceSignalField
(Brick 16) for provenance and TrustModel for gating. Substrate
(Bricks 1–13) untouched.

Cross-brick interactions now enabled:

· Brick 13 (edge damage) → broken edge blocks signal → proposal
  never arrives → trade doesn't happen. Damage on the substrate
  breaks the economy.
· Brick 10 (adaptive conductance) → high-conductance edge → signal
  arrives faster → trade can happen sooner. Learned topology speeds
  up trade.
· Brick 11 (loops) → multiple paths → signal arrives via either →
  trade more reliable. Loop topology makes trade robust.
· Brick 12 (pruning) → pruned edges → signals must reroute →
  possible delay. Pruned topology focuses the economy.
· Brick 8 (agent damage) → dead agents break signal paths → trade
  partitions. Agent death breaks trade.

Experiments

1. demo() — A proposes, signal propagates over 3 hops, B observes
   and accepts at the moment of arrival. Left panel shows signal
   concentration at B's root climbing to ~0.15 over ~10 steps, then
   the red line marks execution. Right panel shows the reserve
   swap (A gives carbon, receives nitrogen; B does the opposite) with
   fee pool at 0.5.
2. Increase fee_rate to 0.20. Substrate takes 20% of each trade.
   A trade of 5.0 moves 5.0 but leaves A with 4.0 nitrogen and B with
   4.0 carbon after fee. Shows the substrate's cut is not cosmetic.
3. Give A low carbon, B low nitrogen. Both have less than 5.0 of
   their give_resource. accept_trade returns proposer_insufficient
   or acceptor_insufficient depending on which side is short. Only
   proposals B can actually satisfy succeed.
4. Damage the substrate (Brick 13) between proposal and acceptance.
   Break the middle edge of the chain. Signal cannot propagate.
   find_pending returns empty. accept_trade returns
   unknown_proposal or expired (depending on timing). Trade
   fails because communication failed.  This is Brick 13 + Brick 17
   cross-validation.
5. Introduce a liar. A proposes 5.0 once, then 0.1, then 5.0, then
   0.1... B's trust model observes erratic magnitudes → trust drops
   → B rejects A's proposals even when they're legitimately sized.
   Trust gates trade even when reserves are sufficient.
6. Rerun with min_trust=0.5 and min_trust=0.8. At 0.5, B trades
   immediately (initial trust = 0.5 passes). At 0.8, B must first see
   ~5 consistent proposals to build trust. The trust threshold
   controls how quickly new trading relationships can form.
7. Test with a species that doesn't want what's offered. Pine
   prefers (carbon, nitrogen). Tomato offers carbon for nitrogen.
   Pine's evaluate_trades returns empty (pine's want == give in the
   channel). Species-preferred-trade constrains the economy to
   complementary pairs — like real mycorrhizal networks where
   different species occupy different niches.
