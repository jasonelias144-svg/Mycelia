# Brick 29: Selection & Evolution

**Wraps:** Brick 27 (extends SporeField → SelectionField)
**Wrapped by:** nothing yet
**File:** `brick29_selection.py`
**Status:** ✅ 14 tests passing

### Purpose

Add **selection + reproduction** to a spore population — the missing
half of evolution that turns Brick 27's hereditary spores into an
actual evolving lineage.

Mechanism (one generation):
1. **Evaluate fitness** — task_fn(spore) → float
2. **Select** — keep top `selection_fraction` by fitness, kill rest
3. **Reproduce** — from keepers, sample parents with fitness-proportional
   weight, spawn `target_population` children with mutation
4. **Kill keepers** — lineage continues via children; new gen = children

Emergent property: **bias evolution**.  The population's `directional_bias`
aligns with the fitness gradient without any brick coding "bias should
point toward source."  Bias evolution is fully emergent from fitness +
selection + mutation + inheritance.

### Theoretical basis

**The missing half of spore semantics.**  Brick 27 introduced spores
that carry learned state.  But spores that carry state *unchanged* are
just "saved checkpoints."  Evolution requires:
- **Variation** — mutation (Brick 27's `mutate`)
- **Selection** — differential reproduction by fitness (Brick 29)
- **Inheritance** — state passed to children (Brick 27's germinate +
  Brick 29's _reproduce)

**The self-referential beauty**: Brick 3's `directional_bias` was
designed for *online* learning (an agent's own experience).  Brick 29
repurposes it for *offline* evolution (phylogenetic selection).  The
same state vector does double duty — **the individual agent's bias is
also the population's heritable trait**.

**Biological analog**: real fungal spores carry DNA that varies via
mutation.  Selection favors spores whose resulting mycelia survive and
reproduce.  Our spores carry *learned* state (bias), mutate that state,
and selection favors biases that improve fitness.  The Lamarckian
element (learned state is heritable) is *more powerful* than biological
evolution — a colony trained in field A can transmit its bias to
generations that will never see field A.

### Interface

```python
class SelectionField(SporeField):
    def __init__(selection_fraction=0.5, mutation_rate=0.05,
                 rng=None, active_decay=0.01, dormant_decay=0.0001)
    # inherited from SporeField: add, step, viable_count, total,
    #   ready_to_germinate, disperse, spores
    # new methods:
    .evaluate_fitness(task_fn) -> dict[id(spore) -> float]
    .step_generation(task_fn, target_population=None) -> dict or None
        # returns {'mean_fitness', 'n_keepers', 'n_children', 'generation'}
    # new state:
    .selection_fraction
    .mutation_rate
    .rng                       # np.random.RandomState
    .fitness_history           # list[float]
    .mean_bias_history         # list[np.ndarray]
    .generation                # int

# Fitness helpers:
fitness_bias2(spore) -> float   # simple: bias[2]
make_gradient_fitness(source_x, source_y, start_x, start_y,
                      n_steps, noise_sigma, seed) -> callable

# Population helper:
make_initial_population(selection_field, n, bias_std=0.5,
                        x=50, y=20, generation=0, rng=None) -> None
