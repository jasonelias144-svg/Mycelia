# Brick 20: Trust-Gated Trade

**Wraps:** Brick 17 (subclasses TradeLedger and TradingEndpoint)
**Wrapped by:** Brick 21 (Quorum Amplification) — will read rate_history
**File:** `brick20_trust_gated_trade.py`
**Status:** ✅ 13 tests passing

### Purpose

Make trade **prices** trust-dependent.  Brick 17 used a fixed 1:1
rate; Brick 20 adjusts the rate based on the receiver's trust in
the proposer.  Low-trust proposers overpay; high-trust proposers
trade on fair terms.

**Three coupled mechanisms**:

1. **`PricingLedger(TradeLedger)`** — extends the ledger with
   `effective_rate(trust) = 1.0 + (1.0 - trust) × rate_penalty`.
   Below `min_trust`: trade rejected with reason "untrusted".
   `quote(pid, trust)` returns `(rate, effective_want)`.  Settlement
   is asymmetric: proposer gives `amount`, receives `amount / rate`.

2. **`TrustTradingEndpoint(TradingEndpoint)`** — on `accept_trade`,
   reads receiver's trust in proposer, computes rate, executes.
   Falls back to Brick 17 behavior with plain `TradeLedger`.

3. **Cross-layer coupling** — trust from Brick 16 (consistency-based
   stats) now sets Brick 17's trade rate.  **Trust is not just a
   filter anymore — it's a price-setting force.**

### Theoretical basis

**Biological**: mycorrhizal exchanges are described as fair-trade
systems — but "fair" terms emerge from relationship history, not
from imposed rules.  A plant that has reliably exchanged carbon for
nutrients for years gets better terms than a newcomer.  Brick 20
models this: trust (accumulated from Brick 16's signal consistency)
determines rate (Brick 17's economic terms).

**The Ents as economic actors**: a pine that has been silent for
seasons pays 1.7× (trust 0.3) for the same trade a tomato gets at
1.1× (trust 0.9).  The Ents' slow communication produces slow trust
building, which produces worse trade terms.  **Not a bug — a
biological feature.**

**The fair-trade principle from the paper** — but emergent, not
explicit.  No brick declares "trusted partners get fair rates."  The
formula `rate = 1 + (1-trust)*penalty` produces that behavior when
trust comes from consistency (Brick 16).  **The fairness is a
consequence, not a design.**

### Interface

```python
class PricingLedger(TradeLedger):
    def __init__(fee_rate=0.05, rate_penalty=1.0, min_trust=0.3)
    # inherited from Brick 17: register_endpoint, register_proposal,
    #   find_pending, execute, proposals, completed_trades,
    #   substrate_fee_pool, endpoints
    .effective_rate(trust) -> float or None   # None if below min_trust
    .quote(pid, trust) -> (rate, effective_want) or (None, None)
    .execute_with_rate(pid, acceptor_ep, step, rate) -> (ok, reason)
    .rate_history  # dict[proposer_id -> list[rates applied]]

class TrustTradingEndpoint(TradingEndpoint):
    # inherited from Brick 17: propose_trade, evaluate_trades, emit
    # overridden:
    .accept_trade(field, ledger, pid, step) -> (ok, reason)
        # if isinstance(ledger, PricingLedger): use pricing
        # else: super().accept_trade (Brick 17 fallback)
```

Design decisions

Decision Rationale
Rate formula = 1 + (1-trust)*penalty Simple, monotonic, tunable. Trust=1.0 → fair, trust<1.0 → premium. Penalty=0 disables pricing
Penalty-only (no discount) Trust=1.0 gets 1.0 rate, never below. "Fair" is the maximum. Prevents arbitrage via trust manipulation
min_trust=0.3 separate from Brick 17's evaluate_trades(min_trust=0.5) Two gates: evaluation filters low-trust proposals (Brick 17), pricing rejects below min_trust (Brick 20). Users can tune each separately. Default: evaluation=0.5 means trades only happen at trust ≥ 0.5 (rate ≤ 1.5); pricing min_trust=0.3 only matters if user lowers evaluation min_trust
Settlement asymmetric: proposer gives amount, receives amount / rate Proposer's reserve was reserved for amount at proposal time. Receiver's wanted amount is adjusted. Simple, matches proposal semantics
Fee on both received amounts fee_p = want_amount × fee_rate, fee_a = give_amount × fee_rate. Symmetric rule, asymmetric amounts. Matches Brick 17's semantics
rate_history[proposer] tracks applied rates Observable evidence that trust affects pricing. Also usable by Brick 21 (quorum amplification) to see if rate history affects quorum thresholds
TrustTradingEndpoint doesn't override execute execute (Brick 17) still works via fallback. New method execute_with_rate handles the pricing path. Cleaner than overriding
accept_trade checks isinstance(ledger, PricingLedger) Polymorphic dispatch. TrustTradingEndpoint with plain TradeLedger → Brick 17 fair rate. TrustTradingEndpoint with PricingLedger → pricing
PricingLedger doesn't override execute Brick 17's execute still works (fair rate implicit). If someone uses PricingLedger with plain TradingEndpoint, they get Brick 17 behavior. This is intentional — pricing is opt-in via the acceptor
proposer_insufficient checks give_amount (not adjusted) Proposer reserved amount at proposal time. Rate doesn't affect their give requirement
acceptor_insufficient checks want_amount (= amount/rate) Receiver's requirement is adjusted by rate. At low trust, receiver gives less, so reserve needed is lower

Validation

Test Proves
test_pricing_rate_calculation Exact numerical: trust 1.0→1.0, 0.5→1.5, 0.3→1.7
test_high_trust_better_rate trust=0.9 → rate 1.1
test_low_trust_punitive_rate trust=0.4 → rate 1.6
test_untrusted_rejected trust below 0.3 → None, trade rejected with "untrusted"
test_rate_penalty_zero_no_discount penalty=0 → rate 1.0 regardless of trust
test_quote_returns_effective_want quote(pid, 0.5) for amount 5 → (1.5, 3.333)
test_trade_executes_with_pricing Key test: full trade at trust 0.5 — A gives 5C, receives 3.17N (not 5N). Exact arithmetic verified
test_fee_computed_asymmetrically Fee pool = 0.167 + 0.25 = 0.417 (asymmetric)
test_rate_history_tracked rate_history["A"] == [1.5]
test_fallback_to_brick17_ledger TrustTradingEndpoint + plain TradeLedger → fair rate (A N = 4.75, not 3.17)
test_effective_want_increases_with_trust Key test: high-trust receives >1.0 more N than low-trust
test_determinism Same setup → identical outcome
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Pricing is exact. All rate values verified to 1e-9.  The formula
  1.0 + (1-trust)*penalty produces exactly the right numbers.
· Settlement is asymmetric. test_trade_executes_with_pricing
  verifies the exact reserve changes: A gives 5C, gets 3.17N; B gives
  3.33N, gets 4.75C.  Not symmetric — the premium goes somewhere.
· Trust affects price. test_effective_want_increases_with_trust
  shows high trust (0.9) receives 4.52N while low trust (0.3) receives
  2.81N.  The same proposal yields different trade outcomes based on
  who's asking.
· Backward compatible. test_fallback_to_brick17_ledger verifies
  TrustTradingEndpoint with a plain TradeLedger behaves identically to
  Brick 17 (fair rate, A gets 4.75N for 5C).
· min_trust is a real gate. test_untrusted_rejected shows
  rejection happens before any resource transfer.
· Determinism preserved.

Composition hooks

Downstream: Brick 21 (Quorum Amplification) will read
rate_history to detect "established trading partners."  A pair
that has traded at consistently fair rates (many successful trades
at high trust) may have a lower quorum threshold — a signal from a
trusted trading partner should carry more weight than a signal
from a stranger.

Upstream: PricingLedger and TrustTradingEndpoint consume:

· Brick 16's TrustModel (via endpoint.trust_model.trust(...))
· Brick 17's TradingEndpoint (via inheritance)
· Brick 18's _mini_substrate (test helper)

Cross-brick interactions now enabled:

· Brick 10–13 (substrate topology) → signal propagation speed
  affects when proposal signal arrives at the receiver.  If the
  substrate is slow, the receiver may not have enough signal
  exposure to build trust (fewer observations = trust stays near
  initial).  Topology affects pricing.
· Brick 18 (collective response) → a quorum firing raises defense
  readiness but doesn't directly affect trust.  However, high-defense
  endpoints may tolerate lower-trust trades (defensive capacity makes
  them less risk-averse).  Future extension could link these.
· Brick 19 (multi-species quorum) → different species have
  different trust baselines.  A pine may require higher trust before
  trading (lower risk tolerance); a tomato may trade more freely.
  Implicitly handled by using the same trust model.

Experiments

1. demo() — two panels:
   · Left: rate vs trust curves for rate_penalty = 0.0, 0.5, 1.0, 1.5.
     Shows how penalty tunes the "trust premium."
   · Right: effective nitrogen received for a 5.0-carbon proposal at
     trust levels 0.3, 0.5, 0.7, 0.9, 1.0.  Shows monotonic growth:
     2.94, 3.33, 3.85, 4.55, 5.00.
2. Multi-round trust buildup.  Run a scenario where A proposes
   5 times (successful trades), B observes each.  Track B's trust
   in A's trade channel over rounds.  Plot rate vs round.  Expected:
   rate falls from 1.5 (initial) → 1.3 → 1.15 → 1.05 → 1.0 as trust
   accumulates.  Emergent: established partners trade at better
   rates than newcomers.
3. Vary rate_penalty to 0.0 (control) vs 2.0 (harsh).  At 0.0,
   all trades happen at 1:1 (Brick 17 behavior).  At 2.0, low-trust
   trades require 3× overpay.  Trust effect is amplified/tuned.
4. Combine with Brick 16's trust decay.  After 20 rounds at high
   trust, stop trading.  Trust decays (0.01 per step).  After 100
   steps, trust drops from 0.9 → 0.5 → new trade at rate 1.5.
   Trust fades → prices rise.  Biological analog: old
   relationships decay.
5. Asymmetric trade chains.  A (trust 0.9 in B's eyes) trades
   with B (trust 0.5 in A's eyes).  A gets fair rate from B
   (trust 0.9 → rate 1.1).  B gets punitive rate from A (trust
   0.5 → rate 1.5).  Asymmetric trust → asymmetric trade terms
   in opposite directions.  In the real world: if A trusts B
   more than B trusts A, A is willing to give B better terms than
   B gives A.
6. Combine with Brick 19 (species thresholds).  Have tomatoes
   (low threshold = easily trusted) and pines (high threshold = hard
   to trust).  A pine pays 1.5× for the same trade a tomato gets
   at 1.1×.  Species determines trust rate of accumulation →
   determines trade terms → determines economic success.
7. Add a "liar trader".  A that proposes once at 5.0 (fair),
   then once at 0.01 (inconsistent).  Trust stats for the trade
   channel show inconsistency → trust drops → next trade at
   punitive rate (or rejected).  The trade layer now has a
   punitive response to inconsistent partners.
8. Fee pool as substrate activity metric.  Track
   ledger.substrate_fee_pool across a multi-endpoint demo.
   Compare a network with high-trust pairs (many trades, low
   prices) vs low-trust pairs (few trades, high prices).  The
   substrate's "income" reflects the trading culture of its
   inhabitants.
