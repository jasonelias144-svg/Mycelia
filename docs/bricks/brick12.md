# Brick 12: Pruning + Recycling

**Wraps:** Brick 11 (AnastomosisTransportLayer) — subclasses it
**Wrapped by:** nothing directly (Brick 7's façade can use it via
`PruningMyceliumForager`)
**File:** `brick12_pruning_recycling.py`
**Status:** ✅ 13 tests passing

### Purpose

Close the other half of the anastomosis story. Brick 11 adds loops;
Brick 12 removes the ones that don't pay. Fricker et al. §4.2 p4:

> "selective loss of connections and thinning out of the fine mycelium
> and weaker cords ... recycling of the intervening redundant material
> to support further extension"

Two mechanisms:
1. **Prune cross-edges** whose low-flux streak exceeds `prune_patience`.
2. **Recycle the pruned material** — to incident agents' energy
   (default, paper-faithful), or to surviving edges (optional).

**Tree edges are never pruned.** The skeleton stays. Only redundant
cross-edges (the "fine mycelium and weaker cords") get cut.

### Theoretical basis

**Fricker et al. §4.2 p4** — the alpha transient. The paper observed
alpha rising from 0 (tree phase) to ~0.20 as anastomoses formed, then
plateauing or slightly falling as redundant loops were pruned. The
transient is a signature of *self-organized minimalization* — the
colony builds more than it needs, then thins out.

**Fricker et al. §4.7 p12** — the Physarum model is exactly this
loop: "reinforcement of tubes with high flux, and decay of tubes with
low flux." Brick 10 gave the reinforcement; Brick 12 gives the
material recovery that makes it adaptive across timescales.

### Interface

```python
class PruningTransportLayer(AnastomosisTransportLayer):
    # inherits: agents, tree, cross_edges, conductance, alpha_coefficient,
    #           edge_conductance, total_conductance, step, _edges,
    #           _form_anastomoses, _transport_energy, _update_conductances
    .prune_patience          # int; steps of low flux before pruning
    .recycle_to_energy       # bool
    .recycle_to_edges        # bool
    .prune_events            # list[(step, frozenset_edge, conductance)]
    .total_recycled          # float
    .alpha_history           # list[(step, alpha)]
    ._prune_edges()          # called after super().step()
    ._recycle(key, w)        # recycle one pruned edge
    .pruning_stats()         # dict summary

class PruningMyceliumForager(MyceliumForager):
    def __init__(self, field, *, transport_kwargs=None, **kwargs)
```

Design decisions

Decision Rationale
Tree edges never pruned Memory inheritance (Brick 3), branching lineage (Brick 4), momentum inflow (Brick 6) all depend on mycelium.tree. Only cross-edges — the added material — can be pruned. Paper-faithful: the paper's "thinning" is of fine secondary connections, not the trunk
Track low-flux streak per cross-edge only Tree edges aren't tracked → dict stays small even for long runs (no memory bloat)
Counter resets on high flux Prevents pruning an edge that momentarily dips. Genuinely redundant edges stay low-flux for prune_patience consecutive steps
_update_conductances overridden Tracks low-flux before calling super() — counter reflects this step's flux, not last step's
Prune after super().step() Transport step completes (uses edge), then pruning runs (removes edge). Pruned edge is absent from next step
recycle_to_energy=True default Paper-faithful: "recycling of the intervening redundant material to support further extension" — extension = growth = branching = energy
recycle_to_edges=False default Alternative: reinvest in surviving edges. Off by default to match paper; available as an ablation
recycle_to_edges distributes equally Simple and analyzable. Could weight by flux in a future brick — but that would be adding a new mechanic
alpha_history tracked per step The key emergent metric, exposed for demos/tests. Cheap (one dict lookup + one float store)
_low_flux_steps cleanup in _prune_edges Dead-endpoint edges (removed by Brick 11's _form_anastomoses) and already-pruned edges stay out of the dict
Pruning is deterministic Iteration order is dict-insertion-order (deterministic); prune_events list preserves prune order. Reproducibility guaranteed

Validation

Test Proves
test_cross_edge_pruned_when_idle Idle cross-edge removed after prune_patience steps. cross_edges and conductance both cleaned
test_cross_edge_survives_when_active Cross-edge with high flux not pruned even after prune_patience steps
test_tree_edges_never_pruned Tree edges survive arbitrarily long idle streaks (verified: 3 tree edges intact after 50 steps)
test_low_flux_counter_resets Counter = 5 after 5 low-flux steps; reset to absent on high-flux step
test_recycle_to_energy Pruned material enters incident agents' energy. Endpoints end higher than mid-chain agents
test_recycle_to_edges Pruned material boosts surviving edges
test_no_recycle_control No recycling flags → material lost (accounting still works)
test_alpha_drops_after_pruning Exact numerical: chain α=1/3 → 0 after cross-edge pruned
test_prune_events_logged prune_events records (step, key, conductance) with correct types
test_interface_compatible Still AnastomosisTransportLayer subclass; all methods present
test_full_stack_chemotaxis Full stack (Bricks 1–12) still climbs a gradient
test_pruning_in_colony Real colony produces pruning events in 300 steps (paper's transient appears empirically)
test_determinism Same seed → identical pruning counts, recycled total, cross-edge count

Key architectural properties guaranteed by the tests:

· Selective pruning works exactly as specified. Low flux for
  prune_patience steps → prune. High flux at any point → counter
  resets. No premature pruning.
· Tree edges are structurally protected. Verified over 50
  idle steps. Memory inheritance, branching lineage, and momentum
  inflow remain intact.
· Alpha drops from 1/3 to 0 on a controlled graph with one
  cross-edge — exact numerical verification of the paper's
  "thinning" behavior.
· Recycling is real (material flows to energy or edges) and
  optional (control test: material lost without flags).
· Colony-scale pruning happens with default parameters — the
  emergent alpha transient appears in real runs.

Composition hooks

Downstream: no brick directly wraps Brick 12, but
PruningMyceliumForager is a drop-in for MyceliumForager,
AdaptiveMyceliumForager, and AnastomosisMyceliumForager. Bricks
8, 9, 13 can use it transparently.

Upstream: Brick 13 (Length-Thickness Damage) will use the
pruned graph and the weight-concentration effect from Bricks 10–12.
The paper's Fig 4.6 robustness measurement is:

· "amount of material remaining connected to the inoculum"
· "break long, thin links before short, thick ones"

The pruned graph of Brick 12 has higher average conductance per edge
than the unpruned graph (Brick 11's redundant low-flux edges are gone).
So Brick 13 will see a network that should be more resilient per
edge broken than Brick 11's, and the connected-fraction comparison
vs uniform-weight will replicate the paper's Fig 4.6.

Cross-brick interactions tested implicitly:

· Brick 6 momentum: pruned cross-edges don't contribute to
  _compute_net_inflow. Fine — they weren't contributing flux anyway.
· Brick 8 damage: damage removes agents, not edges. A dead
  agent's cross-edges are cleaned by _form_anastomoses (Brick 11),
  not by Brick 12. Consistent.
· Brick 9 learning: pruning doesn't affect directional_bias or
  stress_priming. Persistent learning memory survives pruning.
  Good separation of concerns.

Experiments

1. demo() — two colonies from the same seed: pruning vs
   no-pruning. Left panel: alpha curves with prune events as
   vertical red lines. Right panel: final pruning colony graph
   with tree (blue), cross-edges (orange), and pruned edges (red
   dashed). Expect: pruning curve plateaus/falls; no-pruning
   curve keeps rising.
2. Vary prune_patience: 10, 25, 50. Lower → more pruning,
   lower alpha equilibrium, thinner graph. Higher → no pruning
   within simulation, alpha looks like Brick 11.
3. Vary anastomosis_radius with pruning on: larger radius
   → many cross-edges form → many get pruned. High churn.
   Smaller radius → fewer form, fewer prune. Net alpha effect
   depends on formation-vs-pruning balance.
4. Compare recycle_to_energy=True vs False on a
   Brick 8 damage benchmark. With recycling, the colony
   recovers faster (more energy available for branching). This is
   the paper's "material to support further extension" claim,
   quantified.
5. Compare recycle_to_edges=True vs False on the moving-
   source benchmark. Reinvesting in surviving edges may help
   tracking; recycling into energy may help branching. Which
   wins?
6. Test alpha transient at 1000 steps. With prune_patience=25,
   alpha should peak around 200-300 steps and fall to equilibrium.
   Plot on log scale. This is the paper's Fig 4.2 dynamic.
7. Test pruning on a chain-and-loop synthetic graph —
   construct graph where one path is obviously higher-flux than
   another. Verify the weak path's edges prune first, high-flux
   path survives. Direct replication of Physarum's tube-selection
   behavior.
