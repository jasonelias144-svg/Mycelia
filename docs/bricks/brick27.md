# Brick 27: Spore Dispersal & Serialization

**Wraps:** nothing — attaches to Brick 3 (StructuralMemory) as source
**Wrapped by:** nothing yet
**File:** `brick27_spore_dispersal.py`
**Status:** ✅ 16 tests passing

### Purpose

Add **spore** as a new propagation mechanism.  A spore is a serialized
snapshot of a mycelium's state — learned bias, stress priming, species
reference — that can travel, survive dormancy, and germinate into a
new colony.

This introduces a capability none of Bricks 1–26 have: **propagating
a colony's learned state across locations, potentially into new
environments**.

### What's "genetic" vs "learned" in our architecture

| Category | Examples | Carried in spore? |
|---|---|---|
| **Genetic** | species params, turn_rate, sensor_angles | Yes (via species ref) |
| **Learned** | directional_bias, stress_priming | Yes (with mutation) |
| **Structural** | colony tree, conductance, clusters | No — regenerated |

Our spore inherits **more than biology**: biological spores carry only
DNA (Darwinian inheritance); ours carry DNA *plus acquired
characteristics* (Lamarckian inheritance).  A spore from a trained
colony carries the training, not just the species.

### Theoretical basis

**Biological spores**: dispersal + dormancy + resistance.  Fungi
produce spores in response to stress, releasing them into the
environment.  Spores survive harsh conditions (dormancy) and
germinate when conditions improve.  Each spore carries genetic
information for building a new mycelium.

**The engineering possibility**: Bricks 1–26 propagate *within* a
colony (branching, damage recovery, cluster formation).  None
propagate *across locations*.  Spores enable:

- **Cross-environment propagation** — colony at A seeds colony at B
- **Transfer learning across substrates** — learned bias carries over
- **Dormancy** — spores survive barren conditions
- **Evolution** — mutation + selection across generations
- **Lineage tracking** — generation counter, parent references

### Interface

```python
class Spore:
    def __init__(species, directional_bias, stress_priming,
                 x, y, parent_id, generation, creation_step=0,
                 viability=1.0, dormant=True, mutation_accumulated=0.0)
    .mutate(rate=0.05, rng=None) -> None
        # learned-state mutation (bias + priming); species fixed
    .step(dt=1.0, active_decay=0.01, dormant_decay=0.0001) -> None
        # ages spore; dormant decays 100x slower
    .is_viable() -> bool
    .germinate(initial_energy=0.5, noise=0.02, speed=0.5, heading=0.0)
        -> StructuralMemory or None
    # state:
    .species, .directional_bias, .stress_priming, .x, .y,
    .parent_id, .generation, .viability, .dormant, .dead,
    .germinated, .mutation_accumulated

class SporeField:
    def __init__(active_decay=0.01, dormant_decay=0.0001)
    .add(spore) -> spore
    .step(dt=1.0, nutrient_field=None, dormancy_threshold=0.1) -> None
        # ages spores; if field given, sets dormancy from local nutrient
    .viable_count() -> int
    .total() -> int
    .ready_to_germinate(nutrient_field, threshold=0.3) -> list[Spore]
    .disperse(displacement_std=10.0, rng=None) -> None

def sporulate(source_mem, spore_field, x=None, y=None, species=None,
              mutation_rate=0.05, cost=0.3, dormant=True, force=False)
    -> Spore or None

def germinate_colony(spore, branch_prob=0.06, bias_threshold=0.20,
                     max_population=200, initial_energy=0.5)
    -> Mycelium or None
```

Design decisions

Decision Rationale
Spore = numpy arrays + scalars, not a full StructuralMemory Serializable, minimal, no external references except species.  Attaching to a Brick 3 mem would drag in viability/regulator state we don't want to inherit
Spore carries bias + priming but not conductance/clusters/trust Bias and priming are individual learned state (per-agent).  Conductance, clusters, trust are collective — captured by the colony, not by a single agent.  Spore inherits individual memory, colony regenerates structure
Mutation on bias only, not species Species params are fixed (Brick 14 contract).  Mutating bias is "learning variation"; mutating species is "genetic variation" — the latter would require new infrastructure.  Keep it simple
dormant=True default Biologically realistic — spores emerge dormant.  dormant=False opt-in for immediate germination
Dormancy decay is 100× slower Active spores metabolize; dormant spores pause.  Gives an energy/benefit tradeoff: dormant is safer but can't respond immediately
SporeField.step sets dormancy from nutrient Environment-responsive: spores in barren areas go dormant, spores in rich areas wake up.  This is the biologically correct behavior — dormancy isn't fixed, it responds to conditions
sporulate requires energy >= cost Costly reproduction (Brick 14's principle extended to spores).  Parent pays to make spore; a tired parent can't reproduce
germinate returns StructuralMemory, not Mycelium Single-agent unit — the caller wraps in Mycelium (Brick 4) for a full colony, or uses as standalone.  More flexible
germinate_colony helper Convenience for full colony creation.  Uses branch_prob=0.06 etc. defaults matching Brick 7's standard forager
spore.germinated flag A germinated spore can't germinate twice.  Marked when consumed
spore.dead when viability <= 0 Explicit lifecycle end.  is_viable() returns viability > 0 and not dead and not germinated
mutation_accumulated tracks total drift Useful for lineage analysis: "how much has this lineage changed?"
species optional in sporulate Spore can exist without species info — useful for pure-bias serialization tests.  When species given, spore carries it through to germinated mem's species attribution
Spore position is explicit (x, y) Caller can place spore anywhere (parent position by default, or dispersed).  Enables "spore at different location" tests and demos
disperse() gaussian jitter Simple dispersal model.  Realistic — spores scatter via wind/water.  Position moves each step; germination happens at whatever position it lands
No interaction with substrate edges Spores don't require conductance edges; they're outside the substrate.  A spore can "land" at any (x, y) independent of tree topology.  Matches biology — spores are airborne, not embedded in the mycelium

Validation

Test Proves
test_sporulate_requires_energy Parent with 0.2 energy can't make a 0.5-cost spore → returns None
test_sporulate_costs_energy Parent's energy drops by exact cost (0.9 → 0.6)
test_spore_carries_parent_bias Spore's bias == parent's bias (exact, mutation=0)
test_spore_mutation_changes_bias Mutation (rate=0.1) perturbs bias; mutation_accumulated > 0
test_spore_viability_decays 50 active steps at decay=0.01 → viability 0.50
test_dormant_spore_slow_decay Same 50 steps: dormant 0.995 vs active 0.500 — 100× difference
test_spore_germinates_to_mem Germinate returns StructuralMemory at spore's (x, y), with spore's bias
test_germination_inherits_generation Parent gen=3 → spore gen=3 → child gen=4
test_germination_inherits_bias Child mem's bias matches spore's bias exactly
test_spore_field_ages_spores Aggressive decay (0.5/step) kills all 3 spores in 5 steps; field cleans up
test_spore_field_dormancy_from_nutrient Barren field → dormant; rich field → active
test_ready_to_germinate Only spores near nutrient sources are ready; barren-positioned spores excluded
test_dispersal_moves_spores disperse() moves positions by gaussian jitter
test_spore_born_learns_faster Key test: spore-born agent with parent's bias reaches source in 150 steps (d=13.9) vs fresh agent (d=42.1)
test_determinism Same seed → identical outcome
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Sporulation is costly.  Parent pays a real cost.  No free reproduction.
· Inheritance is exact.  With mutation_rate=0, spore bias == parent bias (to 1e-9).  With mutation, difference is real and tracked.
· Dormancy gives 100× longer survival.  Active vs dormant at same time span: viability 0.50 vs 0.995.  Dormancy is a real protective strategy.
· Environment-responsive dormancy.  A spore at the same position is dormant in a barren field, active in a rich one.  Wake/sleep responds to conditions.
· Germination is one-shot.  A germinated spore can't be germinated again.
· Inherited bias has real effect.  test_spore_born_learns_faster is the emergent property: the spore-born agent reaches 3× closer to the source than a fresh agent.  The bias is genuinely useful — not just stored.
· Determinism preserved.

Composition hooks

Downstream: nothing yet.  Natural future bricks could add:

· Brick 28: Spore + Clusters — a spore from an agent in a cluster captures cluster-level bias (post-sync).  Cluster knowledge propagates across colonies.
· Brick 29: Spore + Trust — a spore carries species-level trust data?  Or from a trusted cluster?  Protocol-layer serialization.
· Brick 30: Spore Evolution — mutation rate increases after N generations, or selection pressure favors higher-performing spores.  A genetic-algorithm layer.
· Brick 31: Multi-Environment Dispersal — spores travel across multiple fields.  A colony at A spreads to B, C, D via independent spores.

Upstream: Spore and SporeField consume:

· StructuralMemory (Brick 3) as the source of serializable state
· NutrientField (Brick 1) for environment-responsive dormancy
· Species (Brick 14) as an optional metadata reference

No brick in 1–26 is modified.  All 298 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 3 (structural memory) → learned bias serialized into spore → propagates across colonies.  Memory becomes heritable.
· Brick 4 (branching) → branching creates new agents within a colony; sporulation creates new colonies across locations.  Two different propagation modes.
· Brick 8 (damage recovery) → damage recovery is within colony; spores are across colonies.  Together they give resilience at two scales.
· Brick 9 (learning) → learned bias carries from parent to child via spores.  Network-scale learning now has cross-colony transmission.
· Brick 10 (adaptive conductance) → spores don't carry conductance; each colony develops its own.  Infrastructure is local, memory is portable.

Experiments

1. demo() — three panels:
   · Left: parent colony with developed bias toward NE
   · Middle: spore dispersed to a new location
   · Right: child colony germinated from spore, showing inherited bias driving it toward source
2. Vary mutation_rate: 0.0 (exact), 0.05 (mild), 0.5 (aggressive).  With 0.0, child's bias == parent's bias exactly.  With 0.5, child's bias drifts significantly — over generations, drift accumulates.  Mutation rate is the "evolution speed" dial.
3. Dormancy duration: place spore in barren field for 100, 500, 1000 steps.  Dormant viability: 0.99, 0.95, 0.90.  Active: 0.01, 0, 0.  Dormant spores can wait essentially forever.
4. Multi-generation lineage: sporulate → germinate → grow → sporulate → germinate → ... Track bias over 10 generations.  Without mutation, bias is preserved exactly.  With mutation, bias drifts.
5. Dispersal strategy comparison: spawn N spores at parent position (control) vs disperse them (experimental).  Run both through N steps.  Expected: dispersed spores find more nutrient patches (they explore).  Dispersal is a strategy.
6. Transfer learning demonstration: train a colony on field A (rich field with source at NE).  Sporulate → spore carries NE bias.  Germinate into field B (same source location).  Child colony reaches source faster than a fresh colony.  The training transferred.
7. Spore + cluster integration: take a spore from a cluster member (which has aggregated bias from Brick 23).  The spore inherits the cluster's aggregate bias.  Cluster knowledge propagates across generations.
8. Evolution demo: run N independent colonies, each sporulates a spore at its end.  Collect all spores.  Germinate all.  Compare average bias across generations.  If selection pressure is applied (only surviving spores reproduce), bias adapts.  Evolution without design.
