"""
brick9_network_scale_learning.py
================================
Brick 9 of the artificial mycelial network architecture.

Tests whether the colony learns at a level above any individual
agent — the "network-scale learning" claim that follows from
Bricks 3+4+5 (memory + inheritance + redistribution) but is not
explicitly coded in any brick.

Method:
  - Sequential task: fixed source, fixed start, repeated trials.
  - Three memory regimes:
      "fresh"        — new colony each trial (zero knowledge baseline)
      "reset_memory" — same structure, memory wiped between trials
      "persistent"   — same colony, memory intact
  - Between trials: teleport colony to start, rebuild field.
  - Measure: first_hit_step, mean_alignment, final_population.

Emergent property:
  Wound-resilient distributed memory. Tested by damaging the
  trained colony and re-running: does knowledge survive?

Dependency: brick1..brick8.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField
from brick7_assembly_baseline import MyceliumForager


# ============================================================
# Core helpers
# ============================================================

def _teleport_colony(forager, new_center, bounds=(1.0, 99.0)):
    """Shift all agents so colony centroid is at new_center.
    Clamp to field bounds; reset trace to new start."""
    agents = forager.mycelium.agents
    if not agents:
        return
    positions = np.array([[a.x, a.y] for a in agents])
    current = positions.mean(axis=0)
    offset = np.array(new_center) - current
    for a in agents:
        a.agent.x = float(np.clip(a.agent.x + offset[0], bounds[0], bounds[1]))
        a.agent.y = float(np.clip(a.agent.y + offset[1], bounds[0], bounds[1]))
        a.agent.trace = [(a.agent.x, a.agent.y)]


def _reset_memory(forager):
    """Wipe all non-structural memory (bias, priming, momentum)."""
    for a in forager.mycelium.agents:
        a.directional_bias[:] = 0.0
        a.stress_priming = 0.0
        a.regulator.history = [a.regulator._snapshot()]
    if hasattr(forager.stepper, "momentum"):
        forager.stepper.momentum.clear()


# ============================================================
# Brick 9: Learning Experiment
# ============================================================

class LearningExperiment:
    """Sequential task-learning with three memory regimes."""

    def __init__(self, source, start, n_trials=3, trial_steps=300,
                 hit_threshold=5.0, branch_prob=0.06,
                 bias_threshold=0.20, max_population=50):
        self.source = source
        self.start = start
        self.n_trials = n_trials
        self.trial_steps = trial_steps
        self.hit_threshold = hit_threshold
        self.branch_prob = branch_prob
        self.bias_threshold = bias_threshold
        self.max_population = max_population

    def _make_field(self):
        field = NutrientField(100, 100, initial=0.0)
        field.add_gaussian(self.source[0], self.source[1],
                           amplitude=10.0, sigma=15.0)
        return field

    def _make_forager(self, field):
        return MyceliumForager(
            field, x=self.start[0], y=self.start[1],
            branch_prob=self.branch_prob,
            bias_threshold=self.bias_threshold,
            max_population=self.max_population,
        )

    def _run_trial(self, forager, field):
        first_hit = None
        for step in range(self.trial_steps):
            forager.step(field)
            if first_hit is None:
                pos = forager.positions()
                if len(pos):
                    dists = np.hypot(pos[:, 0] - self.source[0],
                                     pos[:, 1] - self.source[1])
                    if dists.min() < self.hit_threshold:
                        first_hit = step

        final_pos = forager.positions()
        final_pop = len(final_pos)

        if final_pop > 0:
            final_dists = np.hypot(final_pos[:, 0] - self.source[0],
                                   final_pos[:, 1] - self.source[1])
            final_min_dist = float(final_dists.min())

            headings = np.array([a.heading for a in forager.mycelium.agents])
            dirs = np.arctan2(self.source[1] - final_pos[:, 1],
                              self.source[0] - final_pos[:, 0])
            diffs = (headings - dirs + np.pi) % (2 * np.pi) - np.pi
            mean_alignment = float(np.cos(diffs).mean())
        else:
            final_min_dist = float("nan")
            mean_alignment = float("nan")

        return {
            "first_hit": first_hit if first_hit is not None else self.trial_steps,
            "hit_achieved": first_hit is not None,
            "final_min_dist": final_min_dist,
            "final_pop": final_pop,
            "mean_alignment": mean_alignment,
        }

    def run(self, regime="persistent", return_forager=False, seed=0):
        """Run n_trials under the given regime."""
        if regime not in ("fresh", "reset_memory", "persistent"):
            raise ValueError(f"Unknown regime: {regime}")
        np.random.seed(seed)
        results = []
        forager = None
        for trial in range(self.n_trials):
            field = self._make_field()
            if regime == "fresh" or forager is None:
                forager = self._make_forager(field)
            else:
                _teleport_colony(forager, self.start)
                if regime == "reset_memory":
                    _reset_memory(forager)
            metrics = self._run_trial(forager, field)
            metrics["trial"] = trial
            results.append(metrics)
        if return_forager:
            return results, forager
        return results


# ============================================================
# Sweep + damage tests
# ============================================================

def run_learning_curve(source, start, n_trials=3, trial_steps=300,
                       seeds=(0, 1, 2),
                       regimes=("fresh", "reset_memory", "persistent")):
    """Aggregate results over seeds for each regime."""
    curves = {regime: [] for regime in regimes}
    for regime in regimes:
        trajectories = []
        for s in seeds:
            exp = LearningExperiment(source=source, start=start,
                                     n_trials=n_trials,
                                     trial_steps=trial_steps)
            trajectories.append(exp.run(regime, seed=s))
        for trial in range(n_trials):
            curves[regime].append({
                "first_hit": float(np.mean(
                    [t[trial]["first_hit"] for t in trajectories])),
                "alignment": float(np.nanmean(
                    [t[trial]["mean_alignment"] for t in trajectories])),
                "population": float(np.mean(
                    [t[trial]["final_pop"] for t in trajectories])),
            })
    return curves


def run_learning_then_damage(source, start, n_train_trials=3,
                             trial_steps=300, damage_fraction=0.3,
                             seed=0, apply_damage=True,
                             reset_before_damage=False):
    """Train, optionally damage, measure post-damage trial."""
    exp = LearningExperiment(source=source, start=start,
                             n_trials=n_train_trials,
                             trial_steps=trial_steps)
    training_results, forager = exp.run("persistent",
                                        return_forager=True, seed=seed)
    baseline = training_results[-1]

    if apply_damage:
        if reset_before_damage:
            _reset_memory(forager)
        forager.apply_damage(damage_fraction)
    post_damage_pop = forager.population()

    field = exp._make_field()
    _teleport_colony(forager, start)
    post_damage = exp._run_trial(forager, field)

    return {
        "training_trajectory": training_results,
        "baseline": baseline,
        "post_damage": post_damage,
        "post_damage_pop": post_damage_pop,
    }


# ============================================================
# Visualization
# ============================================================

def visualize_learning_curves(curves):
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    colors = {"fresh": "steelblue", "reset_memory": "seagreen",
              "persistent": "darkorange"}
    for regime, metrics in curves.items():
        trials = list(range(len(metrics)))
        axes[0].plot(trials, [m["first_hit"] for m in metrics], "o-",
                     color=colors[regime], label=regime)
        axes[1].plot(trials, [m["alignment"] for m in metrics], "o-",
                     color=colors[regime], label=regime)
        axes[2].plot(trials, [m["population"] for m in metrics], "o-",
                     color=colors[regime], label=regime)
    axes[0].set_xlabel("trial"); axes[0].set_ylabel("first_hit_step")
    axes[1].set_xlabel("trial"); axes[1].set_ylabel("mean alignment")
    axes[2].set_xlabel("trial"); axes[2].set_ylabel("final population")
    for ax in axes:
        ax.legend(); ax.grid(alpha=0.3)
    fig.suptitle("Brick 9 — Learning curves (mean over seeds)")
    plt.tight_layout(); plt.show()


# ============================================================
# Validation Tests
# ============================================================

def test_teleport_moves_colony():
    """Teleport moves all agents so centroid hits the target."""
    np.random.seed(0)
    exp = LearningExperiment(source=(80, 80), start=(10, 10),
                             n_trials=1, trial_steps=60)
    results, forager = exp.run("persistent", return_forager=True, seed=0)
    assert forager.population() >= 1, "empty colony"
    _teleport_colony(forager, (25, 25))
    centroid = forager.positions().mean(axis=0)
    assert np.allclose(centroid, [25, 25], atol=1.0), \
        f"centroid not at target: {centroid}"
    print(f"  PASS teleport             centroid={centroid.round(1)}")


def test_reset_memory_clears_bias_and_priming():
    """Reset memory zeros bias and priming on every agent."""
    np.random.seed(0)
    exp = LearningExperiment(source=(80, 80), start=(10, 10),
                             n_trials=1, trial_steps=200)
    results, forager = exp.run("persistent", return_forager=True, seed=0)
    max_bias_before = max(
        float(np.abs(a.directional_bias).max())
        for a in forager.mycelium.agents) if forager.mycelium.agents else 0.0
    _reset_memory(forager)
    for a in forager.mycelium.agents:
        assert np.all(a.directional_bias == 0.0), "bias not cleared"
        assert a.stress_priming == 0.0, "priming not cleared"
    print(f"  PASS reset memory         max bias was {max_bias_before:.2f}")


def test_persistent_learns():
    """Persistent colony beats reset at trial 2 (memory helps)."""
    seeds = [0, 1, 2]
    persistent_t2, reset_t2 = [], []
    for s in seeds:
        exp1 = LearningExperiment(source=(80, 80), start=(10, 10),
                                  n_trials=2, trial_steps=300)
        persistent_t2.append(exp1.run("persistent", seed=s)[1]["first_hit"])
        exp2 = LearningExperiment(source=(80, 80), start=(10, 10),
                                  n_trials=2, trial_steps=300)
        reset_t2.append(exp2.run("reset_memory", seed=s)[1]["first_hit"])
    p_mean = float(np.mean(persistent_t2))
    r_mean = float(np.mean(reset_t2))
    assert p_mean < r_mean, \
        f"persistent {p_mean:.0f} not faster than reset {r_mean:.0f}"
    print(f"  PASS persistent learns    persistent={p_mean:.0f} < "
          f"reset={r_mean:.0f} (trial 2 first_hit, mean over seeds)")


def test_determinism():
    """Same regime + seed → identical results."""
    exp = LearningExperiment(source=(80, 80), start=(10, 10),
                             n_trials=2, trial_steps=100)
    a = exp.run("persistent", seed=0)
    b = exp.run("persistent", seed=0)
    for ta, tb in zip(a, b):
        assert ta["first_hit"] == tb["first_hit"]
        assert ta["final_pop"] == tb["final_pop"]
    print(f"  PASS determinism          trials={[r['first_hit'] for r in a]}")


def test_returns_n_trials():
    """Run returns exactly n_trials records with the expected keys."""
    exp = LearningExperiment(source=(80, 80), start=(10, 10),
                             n_trials=3, trial_steps=60)
    results = exp.run("fresh", seed=0)
    assert len(results) == 3
    for r in results:
        for key in ("first_hit", "hit_achieved", "final_min_dist",
                    "final_pop", "mean_alignment", "trial"):
            assert key in r
    print(f"  PASS returns n_trials     len={len(results)}")


def test_damage_reduces_performance():
    """Training + damage + trial is slower than training + no damage."""
    seeds = [0, 1, 2]
    no_damage, with_damage = [], []
    for s in seeds:
        r_no = run_learning_then_damage(
            source=(80, 80), start=(10, 10), n_train_trials=3,
            trial_steps=300, damage_fraction=0.3, seed=s,
            apply_damage=False)
        no_damage.append(r_no["post_damage"]["first_hit"])

        r_yes = run_learning_then_damage(
            source=(80, 80), start=(10, 10), n_train_trials=3,
            trial_steps=300, damage_fraction=0.3, seed=s,
            apply_damage=True)
        with_damage.append(r_yes["post_damage"]["first_hit"])

    nd = float(np.mean(no_damage))
    wd = float(np.mean(with_damage))
    assert wd > nd, f"damage didn't slow: {nd:.0f} vs {wd:.0f}"
    print(f"  PASS damage reduces perf  no_damage={nd:.0f}, "
          f"with_damage={wd:.0f}")


def test_damage_memory_survives():
    """Trained + damaged is faster than trained + reset-memory + damaged."""
    seeds = [0, 1, 2]
    kept, wiped = [], []
    for s in seeds:
        r_kept = run_learning_then_damage(
            source=(80, 80), start=(10, 10), n_train_trials=3,
            trial_steps=300, damage_fraction=0.3, seed=s,
            apply_damage=True, reset_before_damage=False)
        kept.append(r_kept["post_damage"]["first_hit"])

        r_wiped = run_learning_then_damage(
            source=(80, 80), start=(10, 10), n_train_trials=3,
            trial_steps=300, damage_fraction=0.3, seed=s,
            apply_damage=True, reset_before_damage=True)
        wiped.append(r_wiped["post_damage"]["first_hit"])

    km = float(np.mean(kept))
    wm = float(np.mean(wiped))
    assert km < wm, \
        f"memory didn't survive damage: kept={km:.0f} vs wiped={wm:.0f}"
    print(f"  PASS memory survives      kept={km:.0f} < wiped={wm:.0f}")


def run_all_tests():
    print("=" * 70)
    print(" Brick 9 — Network-Scale Learning Validation")
    print("=" * 70)
    test_teleport_moves_colony()
    test_reset_memory_clears_bias_and_priming()
    test_persistent_learns()
    test_determinism()
    test_returns_n_trials()
    test_damage_reduces_performance()
    test_damage_memory_survives()
    print("=" * 70)
    print(" All tests passed.")
    print("=" * 70)


# ============================================================
# Demo
# ============================================================

def demo():
    curves = run_learning_curve(
        source=(80, 80), start=(10, 10),
        n_trials=4, trial_steps=300, seeds=(0, 1, 2),
        regimes=("fresh", "reset_memory", "persistent"))
    visualize_learning_curves(curves)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
