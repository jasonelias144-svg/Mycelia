# Brick 28: Cluster-Aggregate Spores

**Wraps:** Brick 27 (adds `ClusterSpore` subclass + `sporulate_from_cluster` helper)
**Wrapped by:** nothing yet
**File:** `brick28_cluster_spores.py`
**Status:** ✅ 13 tests passing

### Purpose

Extend spores (Brick 27) with **cluster-aggregate inheritance**.  A
`ClusterSpore` created from a cluster member carries the **cluster's
mean bias** — not the individual member's bias.

**The conceptual shift**: Brick 27's spores inherit *individual* memory.
Brick 28's spores inherit *collective* memory.  A cluster trained in
heterogeneous conditions produces a compromise spore that neither
parent had individually.

### Emergent property

**Consensus inheritance**: cluster members with correlated-but-distinct
biases produce a spore whose bias is their mean — a direction neither
preferred alone.  When germinated, the child inherits this consensus
knowledge.  This is *not* coded as a rule — it emerges from Brick 23's
aggregation (mean over members) applied to Brick 27's serialization.

### Interface

```python
class ClusterSpore(Spore):
    def __init__(*args, source_cluster=None, **kwargs)
    # new field:
    .source_cluster  # str | None

def sporulate_from_cluster(source_mem, cluster_provider, spore_field,
                            species=None, mutation_rate=0.05, cost=0.3,
                            dormant=True, force=False, x=None, y=None)
    # returns ClusterSpore or None
    # if source_mem in cluster (size >= 2): bias = mean over members
    # else: fallback to individual sporulation (bias = source_mem's own)
```

Design decisions

Decision Rationale
ClusterSpore(Spore) subclass Preserves Brick 27 behavior.  Only adds source_cluster field
source_cluster = f"cluster_{min(members)}" Consistent with Brick 24-26 naming.  Deterministic
Fallback creates ClusterSpore with source_cluster=None Consistent type for downstream code (isinstance checks work).  Downstream can distinguish by checking source_cluster is None
Aggregate = mean Simplest "consensus" definition.  Alternative (median, weighted by trust) would be more sophisticated but harder to test
No clustering of bias directions Naive mean can cancel opposite directions (e.g. NE + SW = 0).  That's a known limitation — for correlated biases (realistic case) it works well
Cost still from source_mem Individual pays for sporulation even when spore inherits cluster aggregate.  Simple, matches Brick 27
Generation from source_mem Spore gen = source_mem gen.  Child gen = spore gen + 1.  Consistent with Brick 27
parent_id = cluster_id when from cluster Lineage: child remembers it came from cluster_0, not from individual 0.  Semantic difference from Brick 27
species not auto-inferred Caller provides if desired.  Consistent with Brick 27
Cluster dissolution after sporulation doesn't affect spore State frozen at sporulation.  Documented by test
_get_mems_map defensive Handles forager, mycelium, or bare agents structures

Validation

Test Proves
test_cluster_spore_aggregate_bias Exact mean: [1,0,0,0,0] + [0,0,0,0,1] → [0.5,0,0,0,0.5]
test_cluster_spore_differs_from_individual Individual gives member's bias; cluster gives mean
test_source_cluster_set source_cluster = "cluster_0"
test_fallback_when_not_in_cluster Not in cluster → source_cluster=None, bias = source_mem's own
test_fallback_no_provider No provider → fallback
test_cost_still_applied Cost deducted from source_mem
test_insufficient_energy Low energy → None
test_child_germinates_with_aggregate Child has aggregate bias
test_generation_inherits parent gen=5 → spore gen=5 → child gen=6
test_dissolution_after_sporulation_frozen Spore bias preserved after cluster dissolves
test_multiple_clusters_distinct Two clusters → distinct spores + distinct source_cluster
test_determinism Same setup → same spore
test_interface_consistent source_cluster, germinate present

Key architectural properties guaranteed by the tests:

· Aggregation is exact.  test_cluster_spore_aggregate_bias checks
  the exact mean to 1e-9.  Not approximate.
· Cluster vs individual is distinguishable.  Same setup, different
  sporulation mode → different spore bias.  The two pathways produce
  different results for the same source.
· Fallback is graceful.  No cluster / no provider → individual
  sporulation with source_cluster=None marker.
· Spore state is frozen.  Dissolution after sporulation doesn't
  alter the spore.  State is captured at the moment of sporulation.
· Determinism preserved.

Composition hooks

Downstream: Brick 29 (Selection) would sample from a population of
spores, evaluating fitness (how well the child performs).  Cluster
spores may be more fit (consensus knowledge generalizes better) than
individual spores — a testable hypothesis.

Upstream: sporulate_from_cluster consumes:

· EquipotentialSubstrate (Brick 23) for cluster detection
· StructuralMemory (Brick 3) instances from cluster members
· SporeField (Brick 27) for storage

No brick in 1–27 is modified.  All 314 prior tests still pass.

Experiments

1. demo() — two panels:
   · Left: bar chart of Member 0's bias, Member 1's bias, and aggregate
   · Right: bar chart of 3 spores (individual from M0, individual from
     M1, cluster aggregate).  The cluster spore has smaller peak but
     wider spread — the "consensus"
2. Vary cluster size: 2, 3, 5, 10 members.  Aggregate bias becomes
   more averaged as size grows.  At 10 members with random biases,
   aggregate approaches zero.  Large clusters can "cancel out" —
   known limitation.
3. Correlated biases test: 5 members, all biased NE (varying
   magnitudes).  Aggregate is strongly NE.  Correlated clusters
   produce strong consensus.  This is the realistic case for real
   colonies.
4. Combine with Brick 22 (damage): cluster dissolves before
   sporulation → fallback to individual.  Cluster dissolves after
   sporulation → spore frozen (aggregate preserved).  Damage timing
   affects knowledge capture.
5. Lineage tracing: spore.parent_id == "cluster_0".  Germinate →
   child.parent_id == "cluster_0".  Chain parent_id through multiple
   generations to trace genealogy.
6. Migration test: sporulate from cluster_0, disperse to new
   location, germinate.  Child colony has cluster_0's aggregate bias.
   Knowledge migrated successfully.
7. Compare individual vs cluster sporulation on a benchmark: train
   M0 on field A (NE source), M1 on field B (N source).  Sporulate
   individual (each) vs cluster.  Germinate all in a field with source
   at NNE (compromise direction).  Cluster spore should reach NNE
   faster than either individual spore — because cluster aggregate
   is closer to NNE.
8. Two-species cluster: no species info carried by default.  Future
   brick could add species to ClusterSpore via species param.
