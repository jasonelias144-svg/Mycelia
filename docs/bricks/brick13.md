# Brick 13: Length-Thickness Damage

**Wraps:** any forager variant (Brick 5, 7, 10, 11, 12) — experiment layer
**Wrapped by:** nothing (closes the Fricker arc)
**File:** `brick13_length_thickness_damage.py`
**Status:** ✅ 15 tests passing

### Purpose

Complete Fricker et al.'s resilience story with the paper's **specific
damage model**: edge-level breakage ordered by **length / conductance**
("long, thin links were broken before short, thick ones," §4.6 p11).
Measure **connected fraction** (Fig 4.6): material remaining connected
to the inoculum ÷ total material.

Two clean comparisons the paper makes, both directly replicated:

1. **Weighted vs uniform at same topology** — isolates the contribution
   of adaptive conductance (Bricks 10–12)
2. **Loops vs no-loops** — isolates the topology contribution (Brick 11)

### Theoretical basis

**Fricker et al. §4.6 p11** — the entire damage model:
> "We chose to look at link breakage rather than node removal,
> which is commonly used in other networks, as the cord is the
> biologically relevant target for attack. Links were broken in
> order, assuming that the probability of breakage increased with
> length and decreased with the thickness of the link. That is
> long, thin links were broken before short, thick ones."

**Fricker et al. §4.6 p11, Fig 4.6** — the empirical claim: weighted
fungal networks retain more connected material than uniform fungal,
Delaunay, or MST networks at the same fraction of material broken.

**Fricker et al. §4.6 p11** — the metric: "the proportion of the
total material cost of the network that remained connected to the
inoculum."

### Interface

```python
class EdgeDamageExperiment:
    def __init__(self, forager, field)
    # accessors (uniform fallback for Brick 5):
    .edge_conductance(p, c) -> float
    .total_conductance() -> float
    # geometry / priority:
    .edge_length(p, c) -> float
    .breakage_priority(p, c) -> float      # length / conductance
    # connectivity:
    .connected_component(root_id=0) -> set[int]
    .connected_fraction() -> float
    # damage:
    .break_edge(p, c) -> None              # tree or cross
    .apply_damage(fraction) -> list[(p, c, priority, w)]
    .damage_sweep(fractions) -> list[(frac, cf)]
    # shadow comparison:
    .make_uniform()                        # same total, uniform weights
```

Design decisions

Decision Rationale
Edges broken, not agents Paper's model: "cord is the biologically relevant target." Brick 8 damaged agents; Brick 13 damages links
Priority = length / conductance Paper's exact rule. Long-thin = high priority = breaks first
Tree edge breaks → tree[child_id] = None Child becomes disconnected root; its subtree becomes a separate component. Preserves Brick 3 memory inheritance and Brick 4 branching lineage
Cross-edge breaks → remove from cross_edges Standard removal; same as Brick 12's pruning but without recycling
Conductance always cleaned Even for tree edges — keeps total_conductance accurate
Uniform fallback for Brick 5 edge_conductance returns 1.0 if the transport has no adaptive dict. Enables direct comparison of Brick 5 (uniform) vs Brick 10 (adaptive) without extra code
make_uniform() sets all to total / n_edges Paper's "same total construction cost" comparison — isolates weight effect from topology effect
_snapshot_graph / _restore_graph Enables damage sweeps without re-running colonies. Shallow copies are safe (all values are ints, floats, frozensets)
apply_damage overshoots on last edge Discrete breaking — you can't break half an edge. Target is a lower bound. Test 7 asserts [0.25, 0.65] range for 0.30 target
connected_fraction = 0 when total = 0 Boundary condition. At 100% damage, all edges broken → CF = 0. At 0% damage → CF = 1.0
Determinism via dict iteration order Python dict iteration is insertion-order; breakage_priority sorted by -priority. Same seed → same break sequence

Validation

Test Proves
test_connected_fraction_full CF = 1.0 before any damage
test_connected_fraction_tree_break Breaking a bridge drops CF; symmetric tree edges give same CF either break order
test_connected_fraction_loop_survives Triangle graph: 0-1 break, CF stays high because 0-2-1 path exists
test_priority_by_length Long edge (100) > short edge (10) at same conductance
test_priority_by_conductance Thin edge (0.5) > thick edge (5.0) at same length
test_damage_order Highest-priority edge breaks first (exact (p, c) verified)
test_damage_fraction_amount 30% target breaks [25–65]% — honest about discrete overshoot
test_weighted_beats_uniform Key test: weighted CF (0.75) > uniform shadow CF (0.67) at 30% damage
test_loops_help Key test: same edge broken, loop graph CF (0.80) > tree CF (0.67)
test_no_damage_no_effect fraction=0 leaves CF = 1.0
test_100_percent_kills fraction=1.0 → CF = 0.0
test_damage_sweep_reversible Sweep restores graph; CF is monotone decreasing in damage fraction
test_interface_compatible All expected methods present
test_full_stack_chemotaxis Full stack (Bricks 1–13) still works without damage
test_determinism Same seed → identical CF after damage

Key architectural properties guaranteed by the tests:

· Breakage order is exactly the paper's rule. Both
  test_priority_by_length and test_priority_by_conductance isolate
  the two contributions to priority (length, conductance) and verify
  the direction of each.
· Weighted networks beat uniform on the same topology.
  test_weighted_beats_uniform constructs 4 hubs × 5 hair, 22 edges
  total, with weighted vs uniform weight allocation. At 30% damage,
  weighted CF = 0.75 > uniform CF = 0.67. This is the paper's
  Fig 4.6 claim, quantified on our substrate.
· Loops improve resilience. test_loops_help compares a 3-edge
  tree vs a 5-edge loop graph with the same total material and the
  same edge broken. CF: tree = 0.67, loop = 0.80.
· Sweep is monotone and reversible. damage_sweep produces a
  proper CF curve without corrupting the graph.

Composition hooks

Downstream: this closes the Fricker arc. No more bricks planned.

Upstream: EdgeDamageExperiment works on any forager variant
with _edges(), mycelium.tree, and optional conductance /
cross_edges. That includes Brick 5 (uniform fallback), Brick 7
(through Brick 6), Brick 10, Brick 11, and Brick 12.

Experiments

1. demo() — three panels:
   · Left: CF vs damage fraction for 3 variants (weighted, uniform
     shadow, tree-only) — the Fig 4.6 replication
   · Middle: weighted graph after 30% damage (broken edges in red)
   · Right: uniform shadow after 30% damage
   Expect: weighted curve is highest, uniform shadow is next,
   tree-only is lowest (or close to uniform). The gap between
   weighted and uniform on the same topology is the weight effect;
   the gap between weighted and tree-only is the topology effect.
2. Vary damage_fraction to 0.5. Both weighted and uniform
   shadows lose more material, but weighted should maintain a
   greater CF margin because its thick edges are still protected.
3. Turn on reinforce_rate=0.01 (slow learning) and re-run.
   Less adaptation → less weight divergence → smaller margin
   between weighted and uniform shadow. Isolates Brick 10's role.
4. Set anastomosis_radius=0 in Brick 11 config (so weighted
   but no loops). Compare to weighted-with-loops (Brick 12) and
   weighted-no-loops (Brick 10). Isolates Brick 11's role.
5. Set prune_patience=∞ (no pruning in Brick 12). Compare
   with and without pruning at 30% damage. Hypothesis: pruning
   concentrates material in surviving edges, improving per-edge
   resilience even though total material is lower.
6. Cross with Brick 8's damage model — apply edge damage
   (Brick 13), then agent damage (Brick 8). Compare colony recovery
   under combined stress. This is where mycelial resilience becomes
   really interesting — a network that loses both edges AND agents
   has to route around damage in both dimensions.
