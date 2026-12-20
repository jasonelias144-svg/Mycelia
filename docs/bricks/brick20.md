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
