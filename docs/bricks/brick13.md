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
