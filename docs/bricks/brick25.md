# Brick 25: Cluster-Level Trade

**Wraps:** Brick 20 (subclasses TrustTradingEndpoint → ClusterAwareTradingEndpoint)
**Wrapped by:** nothing yet (Brick 26 cluster quorum would extend this)
**File:** `brick25_cluster_trade.py`
**Status:** ✅ 14 tests passing

### Purpose

Extend cluster attribution (Brick 24) to the economics layer
(Brick 20).  When a cluster member proposes a trade, the ledger
records the **cluster** as proposer.  Trust accumulates per
cluster.  Pricing uses cluster trust.  **A liar in a cluster makes
the whole cluster pay higher prices.**

**Mechanism** — one change from Brick 20: `propose_trade` registers
the proposal with `cluster_id()` instead of `self.id`, and ensures
the ledger can resolve cluster_id → endpoint for settlement.

**Everything else falls out naturally**:
- Trust accumulation → cluster-level (via Brick 24's emit attribution)
- Pricing → uses cluster trust (Brick 20 unchanged)
- Settlement → resolves cluster_id via `ledger.endpoints` (Brick 20 unchanged)
- Fees → unchanged

### Theoretical basis

**The engineering possibility from Brick 24, cashed in**.  Brick 24
made cluster identity semantic for signals.  Brick 25 makes it
semantic for **economics**.  The mycelial fungus now sees a plant
cluster as a single *economic actor* — not individual hyphal tips.

**Biological analog**: a mycorrhizal fungus trades nutrients with a
plant *root system*, not with individual rootlets.  The plant's
reputation is the plant's reputation — not any single rootlet's.
If one part of the root system signals dishonestly, the fungus's
trust in the whole plant drops.  Guilt by association is real in
plant-fungal economics.

**Emergent property #27**: **cluster reputation as economic force**.
No brick declares "liars make their cluster pay more."  It emerges
from:
- Brick 24: cluster trust drops when any member is unreliable
- Brick 20: pricing is a function of trust
- Brick 25: trade uses cluster trust

Remove any of the three and the effect vanishes.

### Interface

```python
class ClusterAwareTradingEndpoint(TrustTradingEndpoint):
    def __init__(*args, cluster_provider=None, **kwargs)
    # new methods:
    .cluster_id() -> str
        # "cluster_{min(members)}" if all roots in same cluster
        # else self.id
    .is_in_cluster() -> bool
    # overridden:
    .emit(field, channel, amount) -> bool
        # trade channels: uses _emit_trade with cluster_id
        # non-trade channels: uses cluster_id for attribution
    ._emit_trade(field, channel, amount) -> bool
        # uses cluster_id as sender
    .propose_trade(field, ledger, want_resource, amount, step,
                   expires_in=50) -> pid
        # registers proposal with cluster_id as proposer
        # ensures ledger.endpoints[cluster_id] = self
    # inherited unchanged:
    .accept_trade, .evaluate_trades, .sense, .receive, .step
