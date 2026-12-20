# Brick 24: Cluster-Level Signal Attribution

**Wraps:** Brick 16 (subclasses TrustAwareEndpoint → ClusterAwareEndpoint)
**Wrapped by:** Brick 25+ (cluster trade, cluster quorum) — not yet written
**File:** `brick24_cluster_signal_attribution.py`
**Status:** ✅ 15 tests passing

### Purpose

Complete the "cluster as functional unit" abstraction from Brick 23.
When any member of a strongly-coupled cluster emits a signal, the
signal is attributed to the **cluster** — not to the individual
member.  Trust, signal provenance, and downstream interpretation all
operate at cluster level.

**Mechanism** (single conceptual change): `emit()` uses
`self.cluster_id()` as sender instead of `self.id`.  `cluster_id()`
returns `f"cluster_{min(members)}"` if the endpoint's roots are all
in the same cluster, or `self.id` otherwise.

**Trust model doesn't change.**  Brick 16's `TrustModel` tracks trust
per (sender, channel).  The sender key is now the cluster ID.  Trust
accumulates per cluster.  `sense()` looks up trust by cluster ID
transparently.

**Trade and quorum don't change.**  Brick 17 (trade) and Bricks
18–21 (quorum) are untouched.  Trade ledger still keyed by individual;
quorum still counts endpoints individually.  Cluster-level trade and
quorum are future bricks.

### Theoretical basis

**The engineering possibility opened by Brick 23**: if clusters are
functional units for state, they should be functional units for
*identity* too.  A signal doesn't come from "the tip at position (x, y)"
— it comes from "the mycelial cluster here."  Brick 24 formalizes
this.

**Biological analog**: a plant root system communicates as a unit.
When a tomato plant's roots emit a defense signal, the signal doesn't
come from "the tip of rootlet #7" — it comes from "the tomato plant."
The mycorrhizal fungus sees a plant, not an individual hypha.  Brick
24 is the endpoint-level analog: the fungus (signal field) sees a
cluster, not an individual agent.

**Emergent property (guilt by association)**: because trust accumulates
at cluster level, a single liar in a cluster drags down the cluster's
trust.  And a single reliable member raises it.  **The cluster's
reputation is its members' aggregate reputation.**  This is not coded
— it emerges from Brick 16's trust accumulation applied to cluster
sender IDs.

### Interface

```python
class ClusterAwareEndpoint(TrustAwareEndpoint):
    def __init__(*args, cluster_provider=None, **kwargs)
        # cluster_provider: EquipotentialSubstrate (Brick 23) or None
    # new methods:
    .cluster_id() -> str
        # returns "cluster_{min_members}" if all roots in same cluster
        # else returns self.id
    .is_in_cluster() -> bool
        # True if cluster_id() != self.id
    # overridden:
    .emit(field, channel, amount) -> bool
        # sender_id = self.cluster_id() instead of self.id
    # inherited from TrustAwareEndpoint unchanged:
    .sense, .receive, .step
```

Design decisions

Decision Rationale
Subclass TrustAwareEndpoint Preserves all Brick 16 behavior. Only emit is overridden
cluster_provider optional cluster_provider=None → behaves identically to parent. Backward compat
Cluster ID = "cluster_{min(members)}" Stable within a run (min of member set is deterministic). Not "cluster_{union_find_root}" which can vary
all(r in members for r in self.roots) Multi-root endpoints: all roots must be in the same cluster.  Mixed-root endpoints revert to self.id (ambiguous → treat as individual)
cluster_id() computed dynamically Recomputes from cluster_provider.find_clusters() every call.  Correct when clusters change (dissolution, damage) but slightly slower than caching.  Tests verify correctness of change
No trust model sharing Each receiver still has its own TrustModel.  Two receivers in the same cluster track trust for the same cluster IDs independently.  Correct — trust is receiver-relative
No trade integration Brick 17 (trade) is not touched.  Trade ledger records individual proposer IDs, not clusters.  Cluster trade is Brick 25
No quorum integration Brick 18–21 (quorum) is not touched.  Quorum still counts endpoints individually.  Cluster-level quorum is Brick 26
Emit cost unchanged Individual emitter pays carbon cost.  Cluster does not share emission cost.  Costly signaling (Brick 14) still applies per-member
Self-observation not filtered If endpoint emits and senses own emission, its trust model observes cluster_id (self's cluster) as sender.  Pre-existing Brick 16 behavior; harmless
is_in_cluster() convenience Shortcut for cluster_id() != self.id

Validation

Test Proves
test_cluster_id_detected E0, E1 in cluster {0,1,2} → cluster_0
test_cluster_id_isolated E3 isolated → E3
test_cluster_id_no_provider No provider → self.id
test_emission_attributed_to_cluster E0 emits → sender is cluster_0, not E0
test_two_members_same_sender E0 and E1 both emit → both attribute to cluster_0
test_isolated_emission_unchanged E3 emits → sender is E3
test_trust_accumulates_for_cluster 10 rounds → cluster trust = 0.917
test_trust_not_for_individual E0's individual trust stays at 0.5
test_mixed_roots_reverts Endpoint with mixed roots (one in cluster, one not) → self.id
test_cluster_dissolution_reverts Edge conductance drops → cluster breaks → reverts
test_backward_compat_no_provider No cluster_provider → same as Brick 16
test_full_pipeline Emit → propagate → sense → effective = 0.476
test_guilt_by_association One liar in cluster → cluster trust drops from ~0.92 to 0.687
test_determinism Same setup → same result
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Cluster attribution is exact.  test_emission_attributed_to_cluster
  verifies the sender ID is cluster_0, not E0.  No ambiguity.
· Trust is genuinely cluster-level.  test_trust_not_for_individual
  shows E0's individual trust stays at 0.5 while cluster_0's trust rises
  to 0.92 over 10 rounds.  The individual identity is subsumed —
  the receiver never sees E0 as a sender.
· Guilt by association is real.  test_guilt_by_association shows
  a cluster with one honest and one liar has trust 0.687, not 0.92.
  The liar drags down the whole cluster's reputation.
· Dissolution is clean.  test_cluster_dissolution_reverts shows
  when the cluster breaks, emission reverts to individual identity.
  No stale cluster ID.
· Backward compatible.  No provider → identical to Brick 16.
· Determinism preserved.

Composition hooks

Downstream:

· Brick 25 (Cluster-Level Trade) — extend TradingEndpoint with
  cluster-aware proposal/accept.  Trade ledger records cluster ID as
  proposer.  rate_history and pricing (Brick 20) become cluster-level.
· Brick 26 (Cluster-Level Quorum) — extend quorum counting with
  cluster weights.  A cluster of 3 agents counts as weight 3 (or some
  function), not 3 separate 1s.  Species thresholds might interact
  with cluster sizes.

Upstream: ClusterAwareEndpoint consumes:

· EquipotentialSubstrate (Brick 23) for cluster detection
· ProvenanceSignalField (Brick 16) for add_from and delivered_from
· TrustModel (Brick 16) for trust accumulation (unchanged behavior)

No brick in 1–23 is modified.

Cross-brick interactions now enabled:

· Brick 23 (clusters) → cluster identity exists → Brick 24 makes it
  semantic (signal identity)
· Brick 10 (adaptive conductance) → conductance grows → clusters
  form → emissions attributed to clusters
· Brick 11 (loops) → more edges → clusters can span loops
· Brick 12 (pruning) → pruned edges → clusters dissolve → revert
  to individual attribution
· Brick 13 (edge damage) → broken edges → clusters split → revert
· Brick 18 (quorum) → still individual (unchanged); cluster quorum
  is Brick 26
· Brick 21 (cascade) → still individual (unchanged); cluster
  cascade is future work

Experiments

1. demo() — two panels:
   · Left: trust curves for cluster_0 vs E0 over 15 rounds.
     Cluster trust grows to ~0.92, individual trust stays at 0.5.
   · Right: guilt by association.  Cluster with 1 liar → trust
     drops to ~0.69 vs ~0.92 for pure-honest cluster.
2. Add a liar to the cluster: one honest member (E0, consistent
   0.5) + one erratic member (E1, alternating 0.05/0.95).  Trust for
   cluster_0 plateaus lower than 0.92.  The cluster pays for the
   liar's behavior.
3. Compare to individual emission (Brick 16 baseline): E0 emits
   individually (no cluster) → trust tracked for E0.  E0 emits via
   cluster → trust tracked for cluster_0.  Cluster emission shifts
   trust to a new key.
4. Cluster dissolution mid-run: 5 rounds as cluster → trust for
   cluster_0 rises to ~0.85.  6 rounds as individual (cluster broke)
   → trust for E0 starts fresh.  Both trust entries exist; neither
   invalidates the other.  Stale trust entries are harmless.
5. Multi-member cluster trust: E0 (reliable) + E1 (reliable)
   emit alternately.  Trust for cluster_0 accumulates at 2× rate
   (10 observations in 5 rounds instead of 5).  More members →
   faster trust building.
6. Two clusters with different honesty profiles: cluster_0 has
   2 honest members, cluster_3 has 2 honest + 1 liar.  Receiver
   tracks both.  cluster_0 trust rises faster, cluster_3 plateaus
   lower.  Reputation is cluster-specific.
7. Combine with Brick 22 (damage): 5 rounds as cluster (trust
   rises) → edge damage breaks cluster → 5 rounds individual
   (trust for individual rises, trust for cluster_0 stays stale).
   Damage splits trust history.
8. Compare with Brick 21 (quorum amplification): quorum currently
   uses compute_partner_weight(ledger, endpoint_id, ...) — trade
   ledger keyed by individual.  If we later add cluster trade (Brick
   25), quorum could use cluster rate_history → cluster-level weights.
   Brick 24 alone doesn't change quorum behavior.
