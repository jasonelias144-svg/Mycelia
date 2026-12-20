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
