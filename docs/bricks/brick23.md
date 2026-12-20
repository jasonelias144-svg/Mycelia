# Brick 23: Equipotential Substrate Clusters

**Wraps:** any forager variant (Bricks 7, 10, 11, 12) — pure wrapper
**Wrapped by:** nothing yet
**File:** `brick23_equipotential_clusters.py`
**Status:** ✅ 15 tests passing

### Purpose

Add **functional clusters** to the substrate.  Strongly-coupled agents
(connected by edges whose conductance exceeds a threshold) share
certain state variables exactly — energy, directional bias, stress
priming.  This introduces "cluster" as a new organizational level
between individual agent and colony.

**Inspired by** the "equipotential subgraph" concept from CANOS-Switch
(Zgubič et al., 2026).  In power grids, closed switches create
equipotential subgraphs — connected bus sets that must share voltage
and share power balance.  The constraint *emerges from the topology*,
not from a learned decision.  The analog in our substrate: an edge
whose conductance is high enough that treating its endpoints as
separate units becomes misleading.

**Additive only** — no existing brick is modified.  `EquipotentialSubstrate`
is a wrapper around any forager with `.mycelium.agents` and
`.transport._edges()` / `.edge_conductance()`.

### What's NOT here (and why the brick is honest)

The CANOS-Switch paper's *primary* contribution is a **learned discrete
topology optimization framework**: a two-stage GNN that decides which
switches to open/close to minimize thermal overload, trained
unsupervised with a loss composed of thermal + voltage-violation +
power-balance terms, with straight-through estimators for gradient
flow through discrete decisions.

That framework does *not* map onto our substrate:

- **No global objective** — Bricks 1–13 are emergent-dynamics bricks;
  the substrate doesn't *optimize* anything
- **Rule-based topology decisions** — branching (Brick 4) and pruning
  (Brick 12) fire from local rules, not from a trained policy
- **Already-differentiable transport** — Brick 5/10's energy flow is a
  linear function of conductance and energy gap; the machinery that
  makes CANOS-Switch's topology differentiability hard doesn't exist
  in our substrate because our topology changes are local

Those would be *future* bricks (a "learned topology policy" subsystem
of 3–4 bricks: policy interface, objective, differentiable relaxation,
training loop).  Brick 23 is the *smallest* genuine connection: one
concept (equipotential subgraphs), applied as a *constraint*, not as
learned optimization.

### Interface

```python
class EquipotentialSubstrate:
    def __init__(self, forager, conductance_threshold=3.0, sync_every=1)
    # new methods:
    .find_clusters() -> dict[root_id -> list[agent_id]]
        # union-find over strong edges (conductance > threshold);
        # returns only components of size >= 2
    .sync_pass() -> list[record]
        # averages energy, bias, priming across each cluster
    # step:
    .step(field, dt=1.0) -> None
        # runs forager.step(), increments step_count,
        # runs sync_pass() if step_count % sync_every == 0
    # state:
    .step_count, .sync_count, .cluster_history, .sync_log
    # pass-throughs:
    .agents, .population, .positions()
```

Design decisions

Decision Rationale
Wrapper, not subclass Works with any forager variant without inheritance. No brick modified
Union-find for cluster detection O(E α(V)) — near-linear. Simple, well-tested algorithm
Strong edge = conductance > threshold The direct analog of "closed switch" from CANOS-Switch. Conductance is the existing Brick 10 state variable; threshold is the boundary between "weak coupling" and "functional unit"
Threshold = 3.0 by default Mid-range for Bricks 10–12 (conductance ∈ [0.1, 5.0]). Tunable; demos can lower it
Energy averaged, not summed Total preserved. Each member contributes equally (democratic), rather than proportional to their current state (which would defeat the point of "cluster as unit")
Bias averaged element-wise Bias is a 5-element array (one per sensor angle). Element-wise average = "combined response function"
Priming averaged Scalar average = "shared stress history"
Idempotent sync Running sync twice changes nothing (fixed point). Mathematical property of averaging
sync_every=1 default Sync every step. Can be reduced to sync less often (e.g., every 10 steps like CANOS-Switch's per-inference sync)
No signal attribution changes Brick 15's provenance tracking is untouched. Signal emission from one cluster member does NOT attribute to all — that's a future extension
No quorum weighting Brick 18's quorum counting is untouched. Clusters don't count differently for quorum (also future extension)
sync_pass() is public Tests and demos can call it directly without running step(). Useful for controlled experiments
No clamping Energy ∈ [0,1] and mean is in [0,1]. Bias ∈ [-max, max] and mean is in range. Priming ∈ [0,1] and mean is in range. No clamping needed
Clusters of size 1 excluded Single-agent "clusters" have no sync to do. Only size ≥ 2 returned

Validation

Test Proves
test_cluster_detection_simple One strong edge → single cluster {0, 1}
test_cluster_detection_chain All-strong chain → one cluster of 4
test_cluster_detection_two_clusters Weak gap between strong pairs → two separate clusters
test_sync_equalizes_energy Key test: 0.9 and 0.1 → both 0.5 (exact)
test_sync_conserves_energy Total preserved across sync (to 1e-9)
test_sync_equalizes_bias Bias vectors averaged element-wise
test_sync_equalizes_priming Scalar priming averaged
test_threshold_boundary Key test: conductance 2.9 < threshold 3.0 → no sync
test_sync_idempotent Running sync twice → identical state
test_step_triggers_sync step() triggers sync at scheduled intervals
test_cluster_forms_and_dissolves Clusters appear when conductance rises, dissolve when it falls
test_backward_compat_no_strong_edges No strong edges → behavior identical to no Brick 23
test_cluster_in_grown_colony Key test: real colony develops clusters (>1)
test_interface_consistent All expected methods present
test_determinism Same setup → same outcome

Key architectural properties guaranteed by the tests:

· Energy conservation is exact.  test_sync_conserves_energy verifies
  total preserved to 1e-9.  No energy is lost or created by the sync.
· Threshold is a hard boundary.  test_threshold_boundary shows
  conductance 2.9 (below 3.0) produces no sync.  The threshold is
  load-bearing — not a suggestion.
· Idempotency.  Sync is a fixed-point operation.  Running it
  repeatedly doesn't drift.
· Backward compatible.  No strong edges → no clusters → no change.
  Brick 23 is opt-in.
· Clusters appear in real colonies.  test_cluster_in_grown_colony
  shows that adaptive conductance (Brick 10) + anastomosis (Brick 11)
  · reinforcement naturally produces strongly-coupled regions.

Composition hooks

Downstream: nothing yet.  Natural future bricks could add:

· Cluster-level signal attribution — emission from one member
  attributes to all (extending Brick 15's provenance).
· Cluster-level quorum weighting — a cluster counts as one weighted
  unit (weight = sum of member weights) instead of N individual weights
  (extending Brick 18/19/21).
· Learned cluster policy — replace the threshold with a trainable
  membership predictor (this would be the "learned" version from
  CANOS-Switch).

Upstream: EquipotentialSubstrate reads:

· forager.mycelium.agents — for cluster membership
· forager.transport._edges() — for edge enumeration
· forager.transport.edge_conductance(p, c) — for strong-edge detection

No brick is modified.  All 22 previous bricks pass their test
suites unchanged.

Cross-brick interactions now enabled:

· Brick 10 (adaptive conductance) → conductances grow → clusters form.
· Brick 11 (anastomosis) → more edges → more possible clusters.
· Brick 12 (pruning) → weak edges pruned → clusters shift.
· Brick 13 (edge damage) → strong edges broken → clusters dissolve.
  Damage splits clusters.
· Brick 15 (signal field) → signal propagates across clusters
  normally.  After sync, cluster members have identical bias → signal
  response is uniform across the cluster.
· Brick 18–21 (quorum) → clusters respond to quorum uniformly
  (post-sync).  Cluster members defend as one.
· Brick 22 (damage + quorum) → damage that splits clusters means
  the cluster can no longer respond as a coordinated unit.

Experiments

1. demo() — two panels:
   · Left: chain with two clusters {0,1} and {2,3}.  Energy curves
     show sync at step 1, 2, 3 — each cluster equalizes internally
     while staying distinct from the other.
   · Right: real colony grown with Brick 12.  Bar chart shows cluster
     sizes.  Expected: 2–5 clusters of size 2–5.
2. Vary conductance_threshold: 2.0, 3.0, 4.0.  Lower → more
   clusters (smaller threshold = more edges counted as strong).
   Higher → fewer, larger clusters.  Threshold is the "cluster
   granularity" dial.
3. Combine with Brick 13 (edge damage): run a grown colony with
   clusters.  Break an edge inside a cluster.  Re-detect clusters:
   the broken cluster now splits into two smaller clusters (or dissolves
   entirely if the break disconnects both from the rest).  Damage
   splits clusters.  Cluster sync doesn't happen across the break.
4. Combine with Brick 18 (quorum): pre-sync a cluster of 3 agents
   with identical bias.  Run a quorum trigger.  Compare to non-synced
   cluster (with heterogeneous bias).  Post-sync, all cluster members
   respond identically — defense readiness spikes at the same step
   for all three.  Pre-sync, staggered responses.  Cluster sync
   produces cluster-uniform defense response.
5. Combine with Brick 12 (pruning): run a colony with sync_every=1
   and pruning enabled.  Watch clusters grow as conductance rises,
   dissolve as pruning fires.  Cluster dynamics are downstream of
   conductance dynamics.  Plot cluster size distribution over time.
6. Compare sync_every=1 vs sync_every=10: with frequent sync,
   clusters equalize rapidly.  With less frequent sync, transport
   (Brick 5) has more time to smooth energies gradually before sync
   fires.  Frequency is the "coordination vs autonomy" dial.
7. Test threshold = 2.0 on a fresh colony: many small clusters
   (nearly every adjacent pair is strong).  Compare with threshold = 5.0:
   only the most heavily reinforced edges form clusters.  Threshold
   controls the "functional unit" scale.
8. Signal attribution extension (future brick): emit from one
   cluster member, check if all cluster members' provenance records
   it.  Currently no — Brick 23 only syncs bias/energy/priming, not
   signal emission.  This is the natural Brick 24 candidate.
