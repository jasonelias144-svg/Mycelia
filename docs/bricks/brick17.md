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
