"""
brick29_selection.py
====================
Brick 29 of the artificial mycelial network architecture.

Selection + evolution over a population of Spores.

Mechanism:
  - SelectionField(SporeField) — a spore population with selection
  - evaluate_fitness(task_fn) — score each viable spore
  - step_generation(task_fn) — one full cycle:
      1. Evaluate fitness of every viable spore
      2. Select top selection_fraction by fitness (kill others)
      3. Reproduce from keepers (fitness-proportional parent sampling)
      4. Kill keepers (lineage continues via children)
      5. New generation = children

Emergent property: bias evolution.
  Population's directional_bias aligns with fitness gradient without
  any brick coding "bias should point toward source."

Task fitness functions:
  - fitness_bias[2] (simple): direct test of mechanics
  - gradient_fitness (realistic): germinate → move → measure distance

Dependency: brick1, brick2, brick3, brick27.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import HyphalAgent, NutrientField
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick27_spore_dispersal import Spore, SporeField


# ============================================================
# Brick 29: SelectionField
# ============================================================

class SelectionField(SporeField):
    """SporeField with selection + reproduction.

    step_generation() advances one generation:
      evaluate → select → reproduce → kill keepers → children are new gen.
    """

    def __init__(self, selection_fraction=0.5, mutation_rate=0.05,
                 rng=None, active_decay=0.01, dormant_decay=0.0001):
        super().__init__(active_decay=active_decay,
                          dormant_decay=dormant_decay)
        self.selection_fraction = float(selection_fraction)
        self.mutation_rate = float(mutation_rate)
        self.rng = rng if rng is not None else np.random.RandomState(0)
        self.fitness_history = []
        self.mean_bias_history = []
        self.generation = 0

    # --------------------------------------------------------
    # Evaluation
    # --------------------------------------------------------
    def evaluate_fitness(self, task_fn):
        """Score every viable spore.  task_fn(spore) -> float
        (higher = better)."""
        fitness = {}
        for s in self.spores:
            if s.is_viable():
                fitness[id(s)] = float(task_fn(s))
        return fitness

    # --------------------------------------------------------
    # Selection
    # --------------------------------------------------------
    def _select_keepers(self, viable, fitness):
        scored = [(s, fitness.get(id(s), -np.inf)) for s in viable]
        scored.sort(key=lambda x: -x[1])
        n_keep = max(1, int(round(len(scored) * self.selection_fraction)))
        return [s for s, _ in scored[:n_keep]]

    # --------------------------------------------------------
    # Reproduction
    # --------------------------------------------------------
    def _reproduce(self, keepers, fitness, n_children):
        if not keepers or n_children <= 0:
            return []
        parent_fit = np.array([fitness.get(id(p), 0.0) for p in keepers])
        if parent_fit.min() < 0:
            parent_fit = parent_fit - parent_fit.min() + 1e-6
        total = parent_fit.sum()
        probs = (parent_fit / total if total > 0
                 else np.ones(len(keepers)) / len(keepers))

        children = []
        for _ in range(n_children):
            parent = keepers[self.rng.choice(len(keepers), p=probs)]
            child = Spore(
                species=parent.species,
                directional_bias=parent.directional_bias.copy(),
                stress_priming=parent.stress_priming,
                x=parent.x, y=parent.y,
                parent_id=parent.parent_id,
                generation=parent.generation + 1,
                creation_step=parent.creation_step,
                dormant=parent.dormant,
            )
            child.mutate(rate=self.mutation_rate, rng=self.rng)
            children.append(child)
        return children

    # --------------------------------------------------------
    # Generation step
    # --------------------------------------------------------
    def step_generation(self, task_fn, target_population=None):
        viable = [s for s in self.spores if s.is_viable()]
        if not viable:
            return None
        if target_population is None:
            target_population = len(viable)

        fitness = self.evaluate_fitness(task_fn)
        if not fitness:
            return None

        mean_fit = float(np.mean(list(fitness.values())))
        biases = np.array([s.directional_bias for s in viable])
        self.fitness_history.append(mean_fit)
        self.mean_bias_history.append(biases.mean(axis=0))

        keepers = self._select_keepers(viable, fitness)
        keeper_ids = {id(k) for k in keepers}

        # Kill non-keepers
        for s in self.spores:
            if id(s) not in keeper_ids and s.is_viable():
                s.dead = True
                s.viability = 0.0

        children = self._reproduce(keepers, fitness, target_population)

        # Kill keepers (their lineage continues through children)
        for k in keepers:
            k.dead = True
            k.viability = 0.0

        # Add children (new generation)
        for c in children:
            self.add(c)

        self.generation += 1
        return {
            "mean_fitness": mean_fit,
            "n_keepers": len(keepers),
            "n_children": len(children),
            "generation": self.generation,
        }


# ============================================================
# Fitness functions
# ============================================================

def fitness_bias2(spore):
    """Simple fitness: bias[2] (straight-ahead sensor).  Fast, no sim."""
    return float(spore.directional_bias[2])


def make_gradient_fitness(source_x=50, source_y=80,
                          start_x=50, start_y=20,
                          n_steps=80, noise_sigma=2.0, seed=0):
    """Fitness: negative distance from child's final position to source.

    Child starts at (start_x, start_y) heading north (π/2).  Source
    is at (source_x, source_y).  High bias[2] (straight ahead) helps
    child keep moving north → reaches source → high fitness.

    Returns a callable(spore) -> float.
    """
    def task(spore):
        np.random.seed(seed)
        field = NutrientField(100, 100, initial=0.0)
        rng = np.random.RandomState(seed)
        field.grid += rng.normal(0, noise_sigma, field.grid.shape)
        field.grid = np.clip(field.grid, 0.0, None)
        field.add_gaussian(source_x, source_y, amplitude=10.0, sigma=15.0)

        child = spore.germinate(noise=0.0, heading=np.pi / 2)
        if child is None:
            return -1000.0

        child.agent.x = start_x
        child.agent.y = start_y
        child.agent.trace = [(start_x, start_y)]

        for _ in range(n_steps):
            child.step(field)
        return -float(np.hypot(child.x - source_x, child.y - source_y))
    return task


# ============================================================
# Initial population helper
# ============================================================

def make_initial_population(selection_field, n, bias_std=0.5,
                             x=50, y=20, generation=0, rng=None):
    """Add n spores with biases ~ N(0, bias_std^2) to selection_field."""
    if rng is None:
        rng = selection_field.rng
    for _ in range(n):
        bias = rng.normal(0, bias_std, size=5)
        spore = Spore(
            species=None,
            directional_bias=bias,
            stress_priming=0.0,
            x=x, y=y,
            parent_id=-1,
            generation=generation,
        )
        selection_field.add(spore)


# ============================================================
# Validation Tests
# ============================================================

def test_selection_kills_low_fitness():
    """Selection keeps top selection_fraction."""
    sf = SelectionField(selection_fraction=0.5, rng=np.random.RandomState(0))
    make_initial_population(sf, 10, bias_std=0.5)
    fitness = sf.evaluate_fitness(fitness_bias2)
    viable = list(sf.spores)
    keepers = sf._select_keepers(viable, fitness)
    assert len(keepers) == 5, f"expected 5 keepers: {len(keepers)}"
    # All keepers should have higher fitness than all non-keepers
    keeper_ids = {id(k) for k in keepers}
    keeper_fits = [fitness[id(s)] for s in viable if id(s) in keeper_ids]
    non_keeper_fits = [fitness[id(s)] for s in viable
                       if id(s) not in keeper_ids]
    assert min(keeper_fits) >= max(non_keeper_fits), \
        f"selection not top-K"
    print(f"  PASS selection kills low  kept=5, min_keeper={min(keeper_fits):.2f} "
          f">= max_non={max(non_keeper_fits):.2f}")


def test_reproduction_inherits_bias():
    """With mutation_rate=0, children match parent bias exactly."""
    sf = SelectionField(selection_fraction=0.5, mutation_rate=0.0,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 10, bias_std=0.5)
    fitness = sf.evaluate_fitness(fitness_bias2)
    viable = list(sf.spores)
    keepers = sf._select_keepers(viable, fitness)
    children = sf._reproduce(keepers, fitness, 10)
    assert len(children) == 10
    # Each child's bias must match one of the keepers' biases
    keeper_biases = [k.directional_bias.tolist() for k in keepers]
    for c in children:
        assert c.directional_bias.tolist() in keeper_biases, \
            "child bias not in keepers"
    print(f"  PASS reproduction inherits  {len(children)} children match "
          f"{len(keepers)} keepers")


def test_evolution_improves_fitness():
    """With simple fitness = bias[2], mean fitness rises across generations."""
    sf = SelectionField(selection_fraction=0.3, mutation_rate=0.1,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 50, bias_std=0.5)
    initial_fit = np.mean([s.directional_bias[2] for s in sf.spores])
    for _ in range(10):
        sf.step_generation(fitness_bias2)
    final_fit = np.mean([s.directional_bias[2] for s in sf.spores])
    assert final_fit > initial_fit + 0.3, \
        f"fitness didn't grow: {initial_fit:.2f} -> {final_fit:.2f}"
    print(f"  PASS evolution improves  {initial_fit:.2f} -> {final_fit:.2f} "
          f"(+{final_fit - initial_fit:.2f})")


def test_evolution_aligns_bias():
    """Evolution on bias[2] grows bias[2]; other biases stay near 0."""
    sf = SelectionField(selection_fraction=0.3, mutation_rate=0.1,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 50, bias_std=0.5)
    for _ in range(10):
        sf.step_generation(fitness_bias2)
    mean_bias = np.mean([s.directional_bias for s in sf.spores], axis=0)
    assert mean_bias[2] > 0.3, f"bias[2] not aligned: {mean_bias[2]:.2f}"
    for i in [0, 1, 3, 4]:
        assert abs(mean_bias[i]) < 0.3, \
            f"bias[{i}] should stay near 0: {mean_bias[i]:.2f}"
    print(f"  PASS evolution aligns    mean_bias={np.round(mean_bias, 2)}")


def test_no_mutation_converges():
    """With mutation_rate=0, population converges to single genotype."""
    sf = SelectionField(selection_fraction=0.5, mutation_rate=0.0,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 20, bias_std=0.5)
    for _ in range(5):
        sf.step_generation(fitness_bias2)
    biases = [s.directional_bias for s in sf.spores]
    std_bias2 = np.std([b[2] for b in biases])
    assert std_bias2 < 0.01, \
        f"did not converge: std={std_bias2:.4f}"
    print(f"  PASS no mutation converges  std(bias[2])={std_bias2:.4f}")


def test_mutation_preserves_diversity():
    """With mutation_rate=0.1, diversity survives."""
    sf = SelectionField(selection_fraction=0.5, mutation_rate=0.1,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 20, bias_std=0.5)
    for _ in range(5):
        sf.step_generation(fitness_bias2)
    biases = [s.directional_bias for s in sf.spores]
    std_bias2 = np.std([b[2] for b in biases])
    assert std_bias2 > 0.05, \
        f"diversity collapsed: std={std_bias2:.4f}"
    print(f"  PASS mutation diversity  std(bias[2])={std_bias2:.3f}")


def test_generation_increments():
    """After 1 step, children are generation+1."""
    sf = SelectionField(selection_fraction=0.5, mutation_rate=0.05,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 10, generation=0)
    sf.step_generation(fitness_bias2)
    gens = [s.generation for s in sf.spores]
    assert all(g == 1 for g in gens), f"gens={gens}"
    sf.step_generation(fitness_bias2)
    gens = [s.generation for s in sf.spores]
    assert all(g == 2 for g in gens), f"gens={gens}"
    print(f"  PASS generation incr     gen0->1->2")


def test_population_size_stable():
    """step_generation preserves population size."""
    sf = SelectionField(selection_fraction=0.5, mutation_rate=0.05,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 20)
    for _ in range(5):
        sf.step_generation(fitness_bias2)
    assert len(sf.spores) == 20, f"pop={len(sf.spores)}"
    print(f"  PASS population stable   pop={len(sf.spores)}")


def test_handles_zero_viable():
    """No viable spores → step_generation returns None."""
    sf = SelectionField(rng=np.random.RandomState(0))
    result = sf.step_generation(fitness_bias2)
    assert result is None
    print(f"  PASS zero viable         result=None")


def test_fitness_history_recorded():
    """fitness_history and mean_bias_history grow."""
    sf = SelectionField(selection_fraction=0.5, mutation_rate=0.05,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 10)
    for _ in range(3):
        sf.step_generation(fitness_bias2)
    assert len(sf.fitness_history) == 3
    assert len(sf.mean_bias_history) == 3
    print(f"  PASS history recorded    {len(sf.fitness_history)} entries")


def test_gradient_fitness_responds_to_bias():
    """Real simulation: high bias[2] spore gets higher fitness than low."""
    task = make_gradient_fitness(source_x=50, source_y=80,
                                  start_x=50, start_y=20,
                                  n_steps=60, noise_sigma=2.0, seed=0)
    spore_high = Spore(
        species=None,
        directional_bias=np.array([0.0, 0.0, 1.5, 0.0, 0.0]),
        stress_priming=0.0, x=50, y=20,
        parent_id=-1, generation=0)
    spore_low = Spore(
        species=None,
        directional_bias=np.array([0.0, 0.0, -1.5, 0.0, 0.0]),
        stress_priming=0.0, x=50, y=20,
        parent_id=-1, generation=0)
    fit_high = task(spore_high)
    fit_low = task(spore_low)
    assert fit_high > fit_low, \
        f"high bias[2] fit {fit_high:.1f} not > low {fit_low:.1f}"
    print(f"  PASS gradient fitness    high={fit_high:.1f}, low={fit_low:.1f}")


def test_evolution_with_real_simulation():
    """Evolution with gradient fitness: mean fitness improves."""
    task = make_gradient_fitness(source_x=50, source_y=80,
                                  start_x=50, start_y=20,
                                  n_steps=50, noise_sigma=2.0, seed=0)
    sf = SelectionField(selection_fraction=0.4, mutation_rate=0.1,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 20, bias_std=0.5, x=50, y=20)
    sf.step_generation(task)
    initial_mean = sf.fitness_history[0]
    for _ in range(3):
        sf.step_generation(task)
    final_mean = sf.fitness_history[-1]
    assert final_mean > initial_mean, \
        f"fitness didn't improve: {initial_mean:.1f} -> {final_mean:.1f}"
    print(f"  PASS evolution real sim  {initial_mean:.1f} -> {final_mean:.1f}")


def test_determinism():
    """Same seed → identical evolution trajectory."""
    def run():
        sf = SelectionField(selection_fraction=0.5, mutation_rate=0.1,
                            rng=np.random.RandomState(42))
        make_initial_population(sf, 20, bias_std=0.5,
                                 rng=np.random.RandomState(42))
        for _ in range(5):
            sf.step_generation(fitness_bias2)
        return [round(f, 6) for f in sf.fitness_history]
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism         first={r1[0]:.3f}, last={r1[-1]:.3f}")


def test_interface_consistent():
    """Expected methods present."""
    sf = SelectionField()
    for m in ("evaluate_fitness", "_select_keepers", "_reproduce",
              "step_generation"):
        assert hasattr(sf, m) and callable(getattr(sf, m))
    for attr in ("fitness_history", "mean_bias_history", "generation",
                 "selection_fraction", "mutation_rate", "rng"):
        assert hasattr(sf, attr)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 29 — Selection & Evolution Validation")
    print("=" * 72)
    test_selection_kills_low_fitness()
    test_reproduction_inherits_bias()
    test_evolution_improves_fitness()
    test_evolution_aligns_bias()
    test_no_mutation_converges()
    test_mutation_preserves_diversity()
    test_generation_increments()
    test_population_size_stable()
    test_handles_zero_viable()
    test_fitness_history_recorded()
    test_gradient_fitness_responds_to_bias()
    test_evolution_with_real_simulation()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two panels:
    Left:  simple fitness (bias[2]) — mean bias[2] over generations
    Right: real gradient fitness — mean distance to source over gens
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: simple fitness evolution
    ax = axes[0]
    sf = SelectionField(selection_fraction=0.3, mutation_rate=0.1,
                        rng=np.random.RandomState(0))
    make_initial_population(sf, 60, bias_std=0.5,
                             rng=np.random.RandomState(0))
    bias2_hist = []
    for _ in range(15):
        bias2_hist.append(np.mean([s.directional_bias[2]
                                    for s in sf.spores]))
        sf.step_generation(fitness_bias2)

    xs = list(range(len(bias2_hist)))
    ax.plot(xs, bias2_hist, "o-", lw=2, color="darkorange")
    ax.axhline(0.0, color="gray", ls=":", label="initial bias (0)")
    ax.set_xlabel("generation")
    ax.set_ylabel("mean bias[2]")
    ax.set_title("Simple fitness: bias[2] evolves\n"
                 f"final mean = {bias2_hist[-1]:.2f}")
    ax.legend(fontsize=9); ax.grid(alpha=0.3)

    # Panel 2: real simulation evolution
    ax2 = axes[1]
    task = make_gradient_fitness(source_x=50, source_y=80,
                                  start_x=50, start_y=20,
                                  n_steps=60, noise_sigma=2.0, seed=0)
    sf2 = SelectionField(selection_fraction=0.4, mutation_rate=0.1,
                         rng=np.random.RandomState(1))
    make_initial_population(sf2, 25, bias_std=0.5, x=50, y=20,
                             rng=np.random.RandomState(1))
    dist_hist = []
    for _ in range(8):
        sf2.step_generation(task)
        dist_hist.append(-sf2.fitness_history[-1])  # undo negative sign

    xs2 = list(range(1, len(dist_hist) + 1))
    ax2.plot(xs2, dist_hist, "o-", lw=2, color="firebrick")
    ax2.set_xlabel("generation")
    ax2.set_ylabel("mean distance to source")
    ax2.set_title("Real gradient fitness: distance decreases\n"
                  f"final mean = {dist_hist[-1]:.1f}")
    ax2.grid(alpha=0.3)

    plt.suptitle("Brick 29 — Selection & Evolution", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
