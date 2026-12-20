# Brick 26: Cluster Quorum

**Wraps:** Brick 21 (subclasses AmplificationQuorumSensor → ClusterAwareQuorumSensor)
**Wrapped by:** nothing — closes the cluster-as-unit abstraction
**File:** `brick26_cluster_quorum.py`
**Status:** ✅ 9 tests passing

### Purpose

Complete the "cluster as functional unit" abstraction started in
Brick 23.  Bricks 23–25 made clusters the unit for state (23), signal
identity (24), and trade (25).  Brick 26 makes them the unit for
**quorum counting**.

A cluster of 3 tomatoes contributes **one** quorum voice (weighted
by cluster trust), not three.  Quorum now counts **independent
opinions**, not individual sensors.

**The emergent consequence**: **clustering erodes effective quorum
contribution**.  Three isolated tomatoes fire a threshold-2 quorum
in one step; three tomatoes in one cluster don't fire at all.  This
is biologically sensible — "3 branches of one plant sense the threat"
is one plant's opinion, not three independent confirmations.

**Mechanism** (two changes from Brick 21):
1. Group observations by cluster_id (via Brick 23's EquipotentialSubstrate)
2. Apply species threshold to **sum of cluster weights**, with
   separate `min_distinct_clusters` requirement (default 2)

### Theoretical basis

**Quorum sensing as independent-opinion counting.**  In real
bacterial quorum sensing, "N bacteria agree" means N independent
cells.  A colony of 1 bacterium divided into 100 compartments is
still one opinion, not 100.  Brick 26 formalizes this: quorum
measures *distributed agreement*, not raw sensor count.

**The Lord of the Rings point, sharpened**: A single Ent sensing a
threat fires alone if `min_distinct_clusters=1`.  Having 3 branches
of one Ent sense fire is **one Ent sensing**, not 3.  Brick 26 makes
this quantitative: "3 branches" is 1 quorum voice (weight from that
Ent's trust), not 3.

**The engineering possibility opened by Brick 23, fully cashed in**:
clusters became the unit for state (23), identity (24), economy (25),
and now collective defense (26).  Every protocol mechanism now
operates at both individual AND cluster level, with the receiver
choosing which based on its needs.

### Interface

```python
class ClusterAwareQuorumSensor(AmplificationQuorumSensor):
    def __init__(*, cluster_provider=None,
                 min_distinct_clusters=2, **kwargs)
    # inherited from Brick 21: set_partner_weight, clear_partner_weights,
    #   mark_cascade_observed, _threshold_for, apply_boost_species,
    #   cascade_enabled, cascade_channel, cascade_amount, etc.
    # new / overridden:
    ._observer_cluster_id(endpoint) -> str
        # returns cluster_id if endpoint roots all in one cluster
        # else endpoint.id (treated as size-1 cluster)
    .observe_endpoint(step, endpoint, position, channel, sensed)
        # 6-tuples with cluster_id; delegates to _check_species
    ._check_species(step, species_name, channel) -> event or None
        # groups observations by cluster_id
        # checks: min_distinct_clusters, total_weight >= threshold,
        #         cooldown, optional spatial
    # new state:
    .cluster_provider            # EquipotentialSubstrate (Brick 23)
    .min_distinct_clusters       # int

def run_cluster_quorum_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None,
    ledger=None, rate_penalty=1.0, reliability_bonus=1.0,
    cluster_provider=None,
    min_distinct_clusters=2,
    cascade_enabled=True,
    cascade_threshold_factor=0.7,
    cascade_duration=25,
    signal_threshold=0.01,
    amplification_boost=0.3,
)
    # same return shape as Brick 21 runner
    # event dicts have "clusters", "n_clusters", "cluster_weights"
    #                    in addition to Brick 21's "endpoints" etc.
```

Design decisions

Decision Rationale
Subclass AmplificationQuorumSensor Preserves cascade, weights, cooldown, spatial logic. Only _check_species and observe_endpoint are overridden
cluster_provider optional None → all endpoints treated as own size-1 clusters → behaves like Brick 21. Backward compat
min_distinct_clusters=2 default Requires distributed evidence. A single cluster (of any size) cannot fire alone — defeats the point of the quorum mechanism
Cluster weight = max of member weights The most trusted member represents the cluster. Alternative (mean) would dilute trust of a single reliable member. Max is more permissive, useful for demos
partner_weights keyed by cluster_id Runner sets set_partner_weight(cluster_id, weight). Size-1 clusters get partner_weights[ep.id]
6-tuples in _species_observations Consistent with cluster-aware observation. Parent 5-tuples are handled gracefully by len(obs) == 6 check
Cascade emitted once per cluster Cluster fires → one cascade signal per cluster (not per member). Cluster_id as cascade sender (Brick 24-consistent)
Spatial constraint at cluster level If region_radius set, cluster centroids must be within radius. Uses _observer_cluster_id for spatial grouping
observe_endpoint handles 5- or 6-tuples Defensive: if parent's observe_endpoint was somehow called with 5-tuples, my _check_species still works
_check_species groups by cluster_id from obs Dedupe: if E0 and E1 both observed and both in cluster_0, cluster_0 has 2 endpoints but 1 weight
event["n_clusters"] + event["n_endpoints"] Both exposed for downstream analysis. n_clusters drives min_distinct check; n_endpoints reports raw count
event["cluster_weights"] dict Per-cluster weight observable in event record. Useful for debugging / analysis

Validation

Test Proves
test_isolated_fires_at_threshold Key test: 3 isolated tomatoes → 3 clusters → fires. Threshold 2 met with 2 distinct clusters
test_cluster_of_3_does_not_fire Key test: 1 cluster of 3 → 1 distinct cluster < 2 min → doesn't fire. Clustering erodes contribution
test_two_clusters_of_2_fires Key test: 2 clusters of 2 each → 2 distinct, 2 weight → fires
test_min_distinct_1_allows_single_cluster With min=1, high-trust cluster fires alone (weight 2.0 >= threshold 2)
test_weighted_cluster_fires_faster Cluster with weight 2.0 fires at step 1; weight 1.0 at step 2. Weight matters
test_no_cluster_provider_fallback No cluster_provider → each endpoint is own size-1 cluster → Brick 21-like behavior
test_cluster_dissolution_reverts Cluster breaks mid-run → endpoints revert to own clusters → fires again
test_interface_consistent All expected methods present
test_determinism Same setup → same event

Key architectural properties guaranteed by the tests:

· Clustering erodes quorum contribution.  test_cluster_of_3_does_not_fire
  is the emergent property: 3 tomatoes in a cluster contribute 1 voice,
  not 3.  test_isolated_fires_at_threshold is the control: 3 isolated
  tomatoes contribute 3 voices and fire.
· min_distinct is a real constraint.  2 clusters of 2 fire (2 distinct),
  1 cluster of 3 doesn't (1 distinct).  Boundary verified.
· Trust weights matter.  High-trust cluster fires faster than
  low-trust cluster at same cluster count.
· Backward compatible.  No provider → each endpoint is own cluster →
  identical to Brick 21's individual counting.
· Dissolution is clean.  Cluster breaks → reverts to individual.

Composition hooks

Downstream: nothing — closes the cluster-as-unit abstraction.
All four mechanisms (state via 23, signal identity via 24, economy
via 25, collective defense via 26) are now cluster-aware.

Upstream: ClusterAwareQuorumSensor consumes:

· EquipotentialSubstrate (Brick 23) for cluster detection
· AmplificationQuorumSensor (Brick 21) for cascade + weights
· compute_partner_weight (Brick 21) for weight computation from
  PricingLedger.rate_history (Brick 20/25)

Cross-brick interactions now enabled:

· Brick 10 (adaptive conductance) → conductances grow → clusters
  form → quorum counts cluster voices
· Brick 11 (loops) → edges form clusters → fewer distinct voices
· Brick 12 (pruning) → edges pruned → clusters dissolve → more
  distinct voices → quorums fire more easily
· Brick 13 (edge damage) → damage → clusters break → endpoints
  revert to size-1 clusters → quorums easier to fire (but plants are
  now more isolated)
· Brick 24 (cluster signal attribution) → trust accumulates per
  cluster → cluster weight from trust → cluster fires faster
· Brick 25 (cluster trade) → trade rate_history per cluster →
  cluster weight from trade history → trusted clusters fire faster
· Brick 20 (trust pricing) → pricing → rate_history → weight →
  quorum timing (complete chain)

Experiments

1. demo() — two panels:
   · Left: 3 isolated tomatoes.  Signal propagates.  3 clusters
     observe.  Quorum fires at step ~2-3.  Mean defense spikes.
   · Right: 3 clustered tomatoes (one cluster).  Signal propagates.
     All 3 sense.  But 1 distinct cluster < 2 min → no fire.
     Mean defense stays 0.
2. Add 2 more isolated clusters to the right panel — 3 clustered
   · 2 isolated = 2 distinct clusters (cluster_0 + isolated pair).
     Fires!  Quorum fires when clustering is combined with distribution.
3. Vary min_distinct_clusters: 1, 2, 3, 4.  Higher = more
   distributed evidence required.  At 4, only colonies with 4+ distinct
   clusters can fire.
4. Vary cluster size (2, 3, 4, 5).  With fixed threshold 2 and
   min_distinct 2, cluster size doesn't matter for firing — only
   number of distinct clusters.  Cluster size affects weight but
   not distinct count.
5. Combine with Brick 21 cascade: tomato cluster fires → cascade
   emitted once per cluster (not per member).  Pine threshold reduced
   via cascade → pine fires.  Fewer cascade emissions from clustered
   species — but each cascade is stronger per unit.
6. Compare to Brick 19 baseline: same 3 tomatoes, individual
   quorum (Brick 19) vs cluster quorum (Brick 26).  Both clustered:
   · Brick 19: 3 tomatoes sense → 3 weight → fires
   · Brick 26: 3 tomatoes sense → 1 cluster voice → 1 weight, 1 distinct
     → doesn't fire (min_distinct 2 blocks it)
     Brick 26 is strictly stricter.
7. Combine with Brick 22 (damage): cluster breaks → endpoints
   revert to individual clusters → quorum fires.  Damage can
   enable quorum firing (by un-clustering).  Counter-intuitive
   emergent effect: damage makes the colony easier to alarm.
8. Trust-weighted cluster fires faster: with trade history
   from Brick 25, a trusted cluster fires at step 1 while an
   untrusted cluster fires at step 2.  Cluster trust shortens
   collective response time.
