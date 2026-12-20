# Brick 22: Damage + Quorum

**Wraps:** Brick 13 (EdgeDamageExperiment) applied to Bricks 14–21
**Wrapped by:** nothing — closes the extension cycle
**File:** `brick22_damage_quorum.py`
**Status:** ✅ 11 tests passing

### Purpose

The culminating cross-brick test: **does substrate damage break
collective defense?**

Two clusters on the substrate — tomatoes (fast quorum, threshold 2)
and pines (slow quorum, threshold 5) — separated by a bridge edge.
Signal from a tomato triggers the tomato quorum, which emits a cascade
that propagates to the pines and lowers their quorum threshold.

Three regimes tested:

- **Intact bridge**: cascade reaches pines → pines fire.
- **Broken bridge** (via Brick 13 `break_edge`): cascade blocked → pines never fire.
- **Broken bridge + cross-edge loop** (Brick 11): cascade reroutes → pines fire.

The mechanism demonstrates the **entire protocol stack is downstream
of the substrate**:

    Brick 13 edge damage
    → Brick 15 signal field loses propagation paths
    → Brick 21 cascade cannot reach far cluster
    → Brick 18 collective response for that species fails

### Theoretical basis

**Culminating cross-brick emergence.** Every prior brick's claim is
load-bearing here:

- **Brick 13** damages edges (not agents) — long-thin first (the paper's model)
- **Brick 11** provides loops — the structural redundancy that restores resilience
- **Brick 15** propagates signal along surviving edges
- **Brick 18** fires quorums per species
- **Brick 21** cascades across species via threshold reduction

**The paper's central resilience thesis** (Fricker et al. §4.6) was
established at the substrate layer (Brick 13).  Brick 22 extends it to
the protocol layer: **a mycelium that can regrow from damage also
preserves the collective defenses of the plants connected through it.**

This is the "damage matters" result the paper argued for — a real
mycelium's resilience isn't just about hyphal survival, it's about
preserving the collective communication it carries.  Break the colony,
break the forest's alarm system.

### Interface

```python
# New helpers in brick22
class _ClusterForager:
    """Minimal wrapper with .mycelium + .transport."""
    def __init__(mycelium, transport)

def _build_cluster_substrate(n_tomato=3, n_pine=4,
                              has_bridge=True, has_loop=False)
    # returns (forager, mycelium)

def _setup_cluster_scenario(n_tomato=3, n_pine=4,
                              has_bridge=True, has_loop=False,
                              diffusion_rate=0.5)
    # returns (forager, field, tomatoes, pines, all_endpoints)

def _run_scenario(n_tomato=3, n_pine=4, has_bridge=True,
                   has_loop=False, break_bridge=False,
                   n_steps=30, signal_threshold=0.01)
    # wraps setup + optional Brick 13 break_edge + Brick 21 runner
    # returns same shape as Brick 21's result
```

Design decisions

Decision Rationale
_ClusterForager wrapper Minimal interface: mycelium (agents, tree) + transport (edges, conductance, cross_edges). All Bricks 13–21 accept this shape without changes
Chain topology (from _mini_substrate) Simple, verified in earlier bricks. Bridge = tree edge (n_tomato-1, n_tomato)
Manual cross-edge for loop AnastomosisTransportLayer with anastomosis_radius=0.001 disables auto-formation. Cross-edge manually added via cross_edges.add(frozenset(...)) + conductance[key] = 1.0
Loop connects tomato end to pine middle ((n_tomato-1, n_tomato+1)) Longest possible bypass — skips pine 0, forces signal through pine 1 then back-fills pine 0. Maximally surgical loop test
break_bridge via EdgeDamageExperiment.break_edge Reuses Brick 13's tested API. Tests pass even if break_edge is later refactored internally
Uniform conductance 1.0 on all edges Isolates topology effect from conductance effect. All edges are equally "resistant" — damage targets by priority (length/conductance), but with equal conductance, priority = length. Our chain has uniform-length edges, so damage picks by edge index, not by weight — simpler setup
diffusion_rate=0.5 (max_effective_rate) Fastest stable propagation. Signal reaches far end in ~7 steps. Keeps test scenarios short (30 steps)
default_decay=0.0 in signal field Signals don't fade over the test window. Ensures cascade reaches pine regardless of distance
signal_threshold=0.01 in sensor Low enough that far pines register herbivory (~0.05-0.1)
cascade_threshold_factor=0.7 30% reduction. Pine threshold 5 → 3.5. 4 pines × 1.0 = 4.0 ≥ 3.5 → fires
n_pine=4 Critical: below 4, pines don't fire even with cascade (3 < 3.5). At 4, cascade suffices. This is the exact boundary where cascade is necessary and sufficient
break_edge(2, 3) for bridge With n_tomato=3, bridge is edge 2-3. Explicitly passed for clarity
n_steps=30 Enough for full propagation + cascade + pine firing. Verified by control test (both fire at step ~2 and ~7)

Validation

Test Proves
test_control_both_fire Control: tomato @2, pine @7. Both species fire
test_damage_blocks_pine_quorum Key test: bridge broken → tomato fires @2, pine events = 0. Damage defeats collective response
test_loop_restores_pine_quorum Key test: bridge broken + cross-edge → pine fires @~9. Loop restores collective response
test_damage_doesnt_affect_tomato Tomato cluster internally intact → tomato still fires @2. Damage is localized
test_cascade_blocked_at_pine_root Mechanism test: after damage, field.get(pine_root, "cascade") == 0. Cascade physically blocked
test_cascade_reaches_via_loop Mechanism test: with loop, field.get(pine_root, "cascade") > 0.01. Cascade reaches
test_partition_detected connected_component(root_id=0): 7 → 3 nodes after bridge break. Colony physically split
test_pine_quorum_delayed_or_prevented_by_damage Timing comparison: intact @7, damaged @None. Damage prevents pine fire
test_backward_compat_no_damage No damage: both species fire as in Brick 21. No regression
test_determinism Same scenario twice → identical quorum events
test_interface_consistent Helpers expose expected interface

Key architectural properties guaranteed by the tests:

· Damage defeats collective defense. test_damage_blocks_pine_quorum
  shows pine events = 0 after bridge break. Not delayed — prevented.
· Loops restore collective defense. test_loop_restores_pine_quorum
  shows pine fires at ~9 with cross-edge. Brick 11's loop provides
  the alternate cascade path.
· The mechanism is visible. test_cascade_blocked_at_pine_root and
  test_cascade_reaches_via_loop directly observe the cascade signal
  at pine's root: 0.0000 vs 0.0361. Not just outcome — the path is
  measurable.
· Damage is localized. Tomato fires regardless of bridge status —
  its internal cluster is intact. test_damage_doesnt_affect_tomato
  verifies this.
· Partition is structural. test_partition_detected shows the
  colony physically splits: 7 nodes → 3 in tomato component. Damage
  creates a real gap, not just a signal interruption.
· Backward compatible. No damage → identical behavior to Brick 21.
· Determinism preserved.

Composition hooks

Downstream: nothing — Brick 22 closes the extension cycle.

Upstream: consumes

· Brick 13's EdgeDamageExperiment.break_edge (for surgical damage)
· Brick 13's EdgeDamageExperiment.connected_component (for partition detection)
· Brick 11's AnastomosisTransportLayer (for loop capability)
· Brick 15's ProvenanceSignalField (as the signal substrate)
· Brick 16's TrustModel, TrustAwareEndpoint (endpoints)
· Brick 19's _make_species, DEFAULT_QUORUM_THRESHOLDS
· Brick 21's AmplificationQuorumSensor, run_amplified_quorum_scenario
· Brick 18's _mini_substrate

No brick in the entire 22-brick architecture is modified by
Brick 22 — it's a pure integration test.

Experiments

1. demo() — three panels:
   · Left: intact bridge — tomato fires @2, pine fires @7 (via cascade)
   · Middle: broken bridge — tomato fires @2, pine never fires
   · Right: broken bridge + loop — tomato fires @2, pine fires @9
     (via cross-edge)
   The visual contrast: middle panel's pine curve stays flat at 0,
   right panel shows delayed cascade-driven pine rise.
2. Vary n_pine from 2 to 6. At n_pine=3, pine threshold 5 → 3.5, cascade gives 3 * 1.0 = 3.0 < 3.5, doesn't fire even with cascade. At 4 pines, fires. This is the critical cascade threshold — quantifies exactly how many endpoints are needed.
3. Break a different edge — break (1, 2) (inside tomato cluster) instead of bridge. Tomato splits — T2 disconnected from T0, T1. Tomato quorum may delay or fail. Pine still fires via cascade from remaining tomatoes. Damage location matters — a break inside the alarm-emitting cluster is worse than a break in the middle.
4. Vary cascade_threshold_factor: 0.5, 0.7, 0.9. Lower factor → bigger threshold drop → fewer pines needed → cascade fires more easily. Quantifies cascade effectiveness as a function of factor.
5. Multiple damaged edges: break 2 edges (bridge + one inside pine cluster). Pine cluster now splits into two components. Even if cascade reaches one, the other doesn't fire. Compound damage breaks collective response in stages.
6. n_steps sensitivity: with cascade_duration=25 and n_steps=10, does pine fire in the loop case? Probably not (cascade doesn't have time to propagate via longer path). Time-bounded cascade detection — shows the loop test needs enough time for longer propagation.
7. Combine with Brick 20 (trust-gated trade): after damage blocks cascade, do trade patterns change? Pine and tomato should trade less (signal from pine is now "distant" from tomato's perspective). Trust may decay slower or faster depending on this. Damage affects economy.
8. Multi-level damage cascade: 3 clusters (tomato - bean - pine). Break bean-pine bridge. Bean fires (via cascade from tomato), but pine doesn't (cascade from bean blocked too). Three-stage chain — each link must survive for the full cascade.
9. Test at n_tomato=2: tomato threshold = 2, fires with 2 tomatoes. If bridge is (tomato 1, pine 0), breaking disconnects tomato 1 from pine. But tomato 0 and 1 still both see herbivory? Depends on trigger. If trigger is at tomato 0, and bridge is 1-2 (broken), then tomato 0's signal propagates to tomato 1 (edge 0-1 intact) but not to pine. Tomato 1 fires. Pine 0 is root of pine cluster, disconnected. Pine doesn't fire. Minimal tomato cluster still works.
10. Test with n_tomato=1: tomato threshold = 2, only 1 tomato. Quorum can't fire (threshold not met). Cascade never emitted. Even with intact bridge, pine doesn't fire. Minimal tomato cluster too small.
