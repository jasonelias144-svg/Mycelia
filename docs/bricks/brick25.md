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
```

Design decisions

Decision Rationale
Subclass TrustTradingEndpoint Inherits all Brick 17/20 behavior. Only emit, _emit_trade, propose_trade are overridden
cluster_provider optional None → falls back to self.id. Full backward compat
Ledger resolves cluster_id → endpoint via endpoints dict propose_trade sets ledger.endpoints[cluster_id] = self. When settlement needs the proposer, it finds this endpoint. Simplest way to bridge cluster identity and individual settlement
Individual pays, not cluster The endpoint that registered the proposal pays. Since Brick 23 syncs energy across cluster, all members have same energy post-sync — so "individual pays" ≈ "cluster pays" economically. Simpler than cluster accounting
Multiple members can propose Each registers with same cluster_id. endpoints[cluster_id] overwritten by the last proposer. Only last proposer's endpoint is used for settlement if multiple pending — a known simplification (future brick might track per-proposal endpoints)
Cluster ID in ledger, not individual ID rate_history accumulates per cluster (Brick 20 keys by proposer). Trust for cluster affects rate. Economic identity is cluster-level
Emission cost per member Individual still pays for emitting the trade signal. Cluster does not share emission cost. Costly signaling (Brick 14) still applies per-member
evaluate_trades unchanged Brick 17's evaluate reads p["proposer"] from ledger. If it's cluster_0, trust lookup uses cluster_0. No change needed
accept_trade unchanged Brick 20's accept_trade reads p["proposer"] for trust, calls execute_with_rate with same proposer. No change needed
Fallback when no cluster Isolated endpoint → cluster_id() == self.id → all behavior identical to Brick 20
is_in_cluster() convenience Shortcut for cluster_id() != self.id

Validation

Test Proves
test_cluster_proposal_registered A's proposal has proposer=cluster_0
test_ledger_resolves_cluster_for_settlement ledger.endpoints[cluster_0] is A after propose
test_cluster_trust_used_in_pricing Key test: trust 0.5 → rate 1.5. Cluster trust determines rate
test_cluster_trade_executes Key test: exact arithmetic verified — A C=4.75, A N=3.17
test_high_trust_better_rate trust 0.9 → rate 1.1
test_low_trust_punitive_rate trust 0.4 → rate 1.6
test_untrusted_cluster_rejected trust 0.2 < min_trust → "untrusted"
test_guilt_by_association_affects_price Key test: pure-honest cluster gets 4.52 N for 5 C; mixed cluster gets 3.17 N. Liar drags cluster's economic rate up
test_isolated_endpoint_unchanged Key test: no cluster → proposer=self.id, behaves like Brick 20
test_no_provider_fallback No cluster_provider → self.id
test_backward_compat_brick20 Brick 20 endpoints work unchanged with cluster-aware ledger
test_two_cluster_members_both_can_propose A and C both register cluster_0. Both work
test_determinism Same setup → same result
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Cluster trust affects price. test_cluster_trust_used_in_pricing
  checks the exact rate (1.5 for trust 0.5).  No approximation.
· Guilt by association is economic. test_guilt_by_association_affects_price
  compares two scenarios: pure-honest cluster (trust 0.9) vs mixed
  cluster (trust 0.5).  Mixed cluster's members receive 4.52 - 3.17
  = 1.35 fewer units of nitrogen for the same 5-carbon offer.  The
  liar costs the entire cluster 30% of its trade value.
· Isolated endpoints unchanged. test_isolated_endpoint_unchanged
  verifies the fallback: no cluster → self.id → Brick 20 behavior.
· Backward compatible. Brick 20 tests still pass.  PricingLedger
  works with both Brick 20 and Brick 25 endpoints.
· Determinism preserved.

Composition hooks

Downstream: Brick 26 (Cluster Quorum) would extend the same
attribution to collective defense.  Quorum counts cluster members
with cluster weights, not individually.  A trusted cluster counts
more toward a species quorum.

Upstream: ClusterAwareTradingEndpoint consumes:

· PricingLedger (Brick 20) — for rate computation
· EquipotentialSubstrate (Brick 23) — for cluster detection
· ProvenanceSignalField (Brick 16) — for signal attribution
· TrustModel (Brick 16) — for trust accumulation (unchanged)

No brick in 1–24 is modified.  All 275 prior tests still pass.

Experiments

1. demo() — two panels:
   · Left: rate vs cluster trust curves for different rate_penalty values
   · Right: bar chart comparing rates and nitrogen amounts for three
     trust levels (0.9, 0.5, 0.4).  Shows how guilt by association
     directly costs the cluster in trade value
2. Vary rate_penalty: 0.5, 1.0, 2.0.  Higher penalty → bigger
   economic consequence of trust.  At 0.5, a liar costs the cluster
   20% of trade value; at 2.0, 40%.  Penalty is the "reputation
   intensity" dial.
3. Liar detection emerges: set up a cluster with 2 members, one
   honest and one erratic.  Over 10 rounds of proposals + observations,
   track cluster trust and rate.  Expected: trust drops from 0.5 to
   ~0.7 (not 0.92 for pure honest), rate rises to ~1.3.  After ~5
   rounds, the cluster's economic rate reflects its liar.
4. Cluster separation economics: set up two clusters — one pure-honest,
   one with a liar.  Both propose trades.  Receiver accepts both.  The
   honest cluster's members receive more.  Economic selection
   pressure on liar clusters.
5. Trust recovery via honest emissions: cluster with a liar recovers
   if liar stops emitting (only honest members emit for many rounds).
   Trust rises back over time.  Reputation can be rebuilt — takes
   time proportional to prior_weight in TrustModel.
6. Combine with Brick 22 (damage): after substrate damage breaks
   cluster_0, the cluster splits into individuals.  Each individual's
   trust is fresh (0.5).  Their rate is 1.5.  Damage resets
   reputation to individual level.  New cluster, new economy.
7. Cluster fee aggregation: currently fee is paid by individual.
   Future brick could pool fees at cluster level — fee_rate × amount
   is added to a cluster fee pool.  Economic unit becomes cluster
   wallet.
8. Trade ledger persistence: ledger.rate_history is per-cluster.
   After a cluster dissolves, its rate_history is orphaned (still in
   ledger).  If a new cluster forms with the same member IDs, it can
   inherit the old rate_history.  Economic memory persists beyond
   cluster structure — a both-a-feature and a-bug (could be
   exploited).
