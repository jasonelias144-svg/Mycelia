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
