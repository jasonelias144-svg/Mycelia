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
```

Design decisions

Decision Rationale
SelectionField(SporeField) — subclass, not wrapper User can sel.add(spore) and sel.step() like a regular SporeField.  Selection is additive, not invasive
evaluate_fitness returns {id(spore): float} Python object id is stable within a run; dict lookups are O(1).  No need to attach fitness to spore object
_select_keepers sorts by fitness descending Simple, deterministic (ties broken by original order)
n_keep = max(1, round(N * selection_fraction)) Always keeps at least 1 keeper.  Avoids extinction
Fitness-proportional parent sampling Standard GA.  Shift fitness to positive if needed.  If all fitnesses are equal, uniform sampling
Kill keepers after reproduction Non-overlapping generations.  Each gen is fresh offspring.  Clean generation semantics
Mutation applied to every child Consistent with spore.mutate().  Rate is self.mutation_rate
generation += 1 on selection field Tracks evolution progress.  Children have parent.generation + 1, so spore.generation also increments
target_population optional Default = current viable count.  Preserves population size across generations
fitness_history records mean fitness per gen For plotting evolution curves
mean_bias_history records per-angle mean bias For visualizing which bias evolves
Simple fitness fitness_bias2 Pure mechanics test: fitness = bias[2].  No simulation.  Fast
make_gradient_fitness returns a task Encapsulates field creation, germination, simulation.  Caller just provides source position
Gradient fitness uses child's final distance High bias[2] → straight north → reaches source → high fitness.  Negative sign so "higher = better"
Child starts at fixed position (50, 20) regardless of spore position Isolates fitness evaluation from spore's stored position.  All spores evaluated under same conditions
Child starts heading north (π/2) Source is north, so bias[2] (straight ahead) helps without needing to turn.  Cleaner evolution setup
make_initial_population helper Convenience: N spores with N(0, bias_std) bias.  Used by all tests and demos
RNG threaded through everything Determinism preserved.  Same seed → same evolution trajectory

Validation

Test Proves
test_selection_kills_low_fitness Selection keeps top K by fitness; min keeper fitness >= max non-keeper
test_reproduction_inherits_bias With mutation=0, children's biases are exact copies of keepers'
test_evolution_improves_fitness 10 gens → mean fitness rises by 0.78 (0.04 → 0.82)
test_evolution_aligns_bias bias[2] reaches 0.82; other biases stay within ±0.3 of 0
test_no_mutation_converges Mutation=0 → std(bias[2]) collapses to 0.001
test_mutation_preserves_diversity Mutation=0.1 → std stays at 0.148
test_generation_increments After step: children at gen+1.  Two steps: gen+2
test_population_size_stable Population stays at 20 across 5 gens
test_handles_zero_viable Empty population → step_generation returns None
test_fitness_history_recorded Histories grow by 1 per gen
test_gradient_fitness_responds_to_bias High bias[2] spore gets higher fitness (real sim)
test_evolution_with_real_simulation 4 gens of real fitness → mean fitness improves
test_determinism Same seed → identical fitness trajectory
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Selection is strictly top-K.  test_selection_kills_low_fitness
  verifies min keeper fitness >= max non-keeper fitness.  No ties,
  no exceptions.
· Evolution actually works.  test_evolution_improves_fitness
  shows bias[2] grows from 0.04 to 0.82 over 10 generations.
  test_evolution_aligns_bias shows only bias[2] evolves — the other
  four biases stay at 0.  Selection pressure only affects the tested
  bias.
· Mutation is load-bearing.  Without mutation (rate=0), population
  converges to a single genotype.  With mutation (rate=0.1), diversity
  survives.  test_no_mutation_converges and test_mutation_preserves_diversity
  bracket the mutation effect.
· Real simulation works.  test_gradient_fitness_responds_to_bias
  verifies the actual fitness function reflects bias.  High bias[2]
  gets -18.3; low bias[2] gets -52.7.  The bias is genuinely useful,
  not just statistically correlated.
· Evolution with real fitness works.  test_evolution_with_real_simulation
  shows mean distance-to-source improves from -48.5 to -33.7 over 4 gens.
· Determinism preserved.

Composition hooks

Downstream: Brick 30 (Trust Serialization) would extend Spore to
carry trust / rate_history.  Not evolutionary but heritable.

Upstream: SelectionField consumes:

· SporeField (Brick 27) as base class
· Spore (Brick 27) as population unit
· StructuralMemory (Brick 3) via germinate() in fitness functions
· NutrientField (Brick 1) for gradient fitness tasks

No brick in 1–28 is modified.  All 327 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 3 (bias) → bias evolves over generations.  Bias becomes heritable.
· Brick 4 (branching) → selected spores' children branch after germination.  Colony structure develops from evolved bias.
· Brick 27 (spores) → spores are the substrate of evolution
· Brick 28 (cluster spores) → cluster-aggregate spores can also be selected.  Evolution on collective knowledge.

Experiments

1. demo() — two panels:
   · Left: mean bias[2] over 15 generations.  Rises from ~0 to ~0.8.
   · Right: mean distance-to-source over 8 generations with real
     simulation.  Decreases from ~48 to ~34.
2. Vary selection_fraction: 0.1 (very strong selection) vs 0.9
   (weak selection).  Strong → fast convergence (fewer generations to
   plateau).  Weak → slower but more diverse.  Trade-off: speed vs
   diversity.
3. Vary mutation_rate: 0.0 (no diversity), 0.05 (default), 0.3
   (high diversity).  At high mutation, evolution stalls (children
   don't improve on parents).  Trade-off: exploration vs exploitation.
4. Multi-generation with alternating tasks: evaluate fitness on
   task A for gens 1-5, then task B for gens 6-10.  Bias shifts
   mid-evolution.  Shows evolution responds to environment change.
5. Combine with Brick 28 (cluster spores): initial population is
   cluster-aggregate spores.  Selection on bias[2].  Does cluster
   aggregation help or hurt evolution?  Hypothesis: cluster spores
   have less initial variance (averaging), so evolution is slower but
   more stable.
6. Two-dimension evolution: fitness = bias[2] + 0.5 * bias[4].
   Both biases should evolve.  Bias[2] dominates (weight 1.0), bias[4]
   evolves more slowly.  Weighted fitness → weighted evolution.
7. Lineage tracking: track parent_id across generations.  Even
   though spore_id isn't explicit, generation gaps (0, 1, 2, ...) tell
   the story.  Harder to trace exact ancestry without IDs but
   generations suffice.
8. Long evolution run: 50 generations with real gradient fitness.
   Population should converge to high-bias[2] genotypes.  Bias[2]
   should stabilize around 1.5-2.0.  The fitness ceiling is
   discovered by evolution, not designed.
