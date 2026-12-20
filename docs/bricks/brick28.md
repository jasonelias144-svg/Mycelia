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
