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
