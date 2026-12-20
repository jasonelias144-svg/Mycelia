"""
brick8_damage_healing.py
========================
Brick 8 of the artificial mycelial network architecture.

An experimental layer over Brick 7. Introduces:

  1. Three damage patterns:
     - "random"    — uniform random k agents (Brick 7 baseline)
     - "clustered" — k agents nearest a spatial center (contiguous wound)
     - "sector"    — k agents nearest an angular direction (bite out of colony)

  2. A healing loop measuring:
     - recovery_time      : steps until population returns to pre-damage size
     - recovery_ratio     : final_pop / pre_pop
     - wound_repop        : does the colony regrow INTO the damaged region?

  3. A sweep runner over {damage_pattern} × {damage_fraction}.

Key emergent property tested:
  Branching (Brick 4) + transport (Brick 5) + memory (Brick 3) allow the
  colony to HEAL wounds that a non-branching agent cannot survive.

Dependency: brick1..brick7.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField
from brick7_assembly_baseline import DynamicField, MyceliumForager


# ============================================================
# Brick 8: Damage Experiment
# ============================================================

class DamageExperiment:
    """Wraps a MyceliumForager + field with patterned damage and healing."""

    def __init__(self, forager: MyceliumForager, field: NutrientField):
        self.forager = forager
        self.field = field
        self.history = []

    # --- snapshot ---
    def _snapshot(self):
        pos = self.forager.positions()
        return {
            "step": self.forager.transport.step_count,
            "population": len(pos),
            "positions": pos.copy() if len(pos) else np.zeros((0, 2)),
        }

    # --- warm-up ---
    def warm_up(self, steps, dt=1.0):
        for _ in range(steps):
            self.forager.step(self.field, dt)
            if hasattr(self.field, "advance"):
                self.field.advance(dt)
            self.history.append(self._snapshot())
        return self.history[-1] if self.history else self._snapshot()

    # --- damage ---
    def apply_damage(self, pattern="random", fraction=0.3, **kwargs):
        """Apply damage. Returns the positions of the damaged agents."""
        agents = self.forager.mycelium.agents
        n = len(agents)
        if n == 0:
            return np.zeros((0, 2))

        positions = np.array([[a.x, a.y] for a in agents])
        k = min(n, max(1, int(round(fraction * n))))

        if pattern == "random":
            indices = np.random.choice(n, size=k, replace=False).tolist()
        elif pattern == "clustered":
            if "center" in kwargs:
                cx, cy = kwargs["center"]
            else:
                cx, cy = positions[np.random.randint(n)]
            dists = np.hypot(positions[:, 0] - cx, positions[:, 1] - cy)
            indices = np.argsort(dists)[:k].tolist()
        elif pattern == "sector":
            centroid = positions.mean(axis=0)
            angle = kwargs.get("angle", np.random.uniform(0, 2 * np.pi))
            agent_angles = np.arctan2(positions[:, 1] - centroid[1],
                                       positions[:, 0] - centroid[0])
            diffs = np.abs((agent_angles - angle + np.pi) % (2 * np.pi) - np.pi)
            indices = np.argsort(diffs)[:k].tolist()
        else:
            raise ValueError(f"Unknown damage pattern: {pattern}")

        ids_to_kill = {id(agents[i]) for i in indices}
        damaged_positions = []
        for i in indices:
            agents[i].regulator.integrity = 0.0
            agents[i].regulator.dead = True
            damaged_positions.append([agents[i].x, agents[i].y])

        surviving = [a for a in agents if id(a) not in ids_to_kill]
        dead = [a for a in agents if id(a) in ids_to_kill]
        self.forager.mycelium.agents = surviving
        self.forager.mycelium.dead_agents.extend(dead)
        return np.array(damaged_positions) if damaged_positions else np.zeros((0, 2))

    # --- healing ---
    def heal(self, max_steps, target_population, tolerance=0.05, dt=1.0):
        """Run until population >= target*(1-tol), or max_steps.
        Returns: recovery_time (int) or np.inf.
        """
        target = target_population * (1.0 - tolerance)
        for t in range(max_steps):
            self.forager.step(self.field, dt)
            if hasattr(self.field, "advance"):
                self.field.advance(dt)
            self.history.append(self._snapshot())
            if self.forager.population() >= target:
                return t + 1
        return np.inf


# ============================================================
# High-level runner
# ============================================================

def run_damage_recovery(
    forager_factory,        # (field) -> MyceliumForager
    field_factory,          # (seed) -> NutrientField
    seed,
    warm_up_steps=200,
    recovery_steps=400,
    damage_pattern="random",
    damage_fraction=0.3,
    freeze_branching_at_damage=False,
    return_snapshots=False,
):
    np.random.seed(seed)
    field = field_factory(seed)
    forager = forager_factory(field)
    exp = DamageExperiment(forager, field)

    pre = exp.warm_up(warm_up_steps)
    pre_pop = pre["population"]
    pre_positions = pre["positions"]

    if pre_pop == 0:
        return {
            "seed": seed, "pre_pop": 0, "post_damage_pop": 0, "final_pop": 0,
            "recovery_time": np.inf, "recovery_ratio": 0.0,
            "wound_repop": np.nan, "damaged_positions": np.zeros((0, 2)),
            "wound_center": None, "wound_radius": None,
        }

    if freeze_branching_at_damage:
        forager.mycelium.branch_prob = 0.0

    damaged = exp.apply_damage(pattern=damage_pattern,
                                fraction=damage_fraction)
    post_damage_pop = forager.population()
    post_damage_snap = exp._snapshot()

    # wound geometry (clustered only)
    wound_center, wound_radius, pre_in_wound = None, None, None
    if damage_pattern == "clustered" and len(damaged) > 0:
        wound_center = damaged.mean(axis=0)
        wound_radius = max(5.0, float(np.max(np.hypot(
            damaged[:, 0] - wound_center[0],
            damaged[:, 1] - wound_center[1]))))
        pre_in_wound = int(np.sum(np.hypot(
            pre_positions[:, 0] - wound_center[0],
            pre_positions[:, 1] - wound_center[1]) < wound_radius))

    recovery_time = exp.heal(recovery_steps, target_population=pre_pop,
                              tolerance=0.05)
    final = exp._snapshot()

    # wound repopulation
    wound_repop = np.nan
    if wound_center is not None and pre_in_wound and pre_in_wound > 0:
        post_in_wound = int(np.sum(np.hypot(
            final["positions"][:, 0] - wound_center[0],
            final["positions"][:, 1] - wound_center[1]) < wound_radius))
        wound_repop = post_in_wound / pre_in_wound

    result = {
        "seed": seed,
        "pre_pop": pre_pop,
        "post_damage_pop": post_damage_pop,
        "final_pop": final["population"],
        "recovery_time": recovery_time,
        "recovery_ratio": final["population"] / pre_pop,
        "wound_repop": wound_repop,
        "damaged_positions": damaged,
        "wound_center": wound_center,
        "wound_radius": wound_radius,
    }
    if return_snapshots:
        result["snapshots"] = [pre, post_damage_snap, final]
    return result


# ============================================================
# Default factories
# ============================================================

def _patchy_field_factory(seed):
    field = DynamicField(100, 100)
    rng = np.random.RandomState(seed + 1000)
    for _ in range(15):
        field.add_source(rng.uniform(10, 90), rng.uniform(10, 90),
                        amplitude=8.0, sigma=6.0)
    return field


def _standard_forager_factory(field):
    return MyceliumForager(field, x=50, y=50, branch_prob=0.06,
                          bias_threshold=0.20, max_population=100)


# ============================================================
# Visualization
# ============================================================

def visualize_story(result, title="Damage & Healing"):
    snapshots = result.get("snapshots")
    if snapshots is None:
        raise ValueError("Pass return_snapshots=True to use this visualizer.")
    pre_snap, dmg_snap, post_snap = snapshots

    fig, axes = plt.subplots(1, 3, figsize=(15, 5.5))
    labels = [
        f"Pre-damage  (pop={pre_snap['population']})",
        f"After damage  (pop={dmg_snap['population']})",
        f"After healing  (pop={post_snap['population']})",
    ]
    for ax, label, snap in zip(axes, labels, snapshots):
        ax.scatter(snap["positions"][:, 0], snap["positions"][:, 1],
                  c="steelblue", s=30, edgecolors="k", linewidths=0.4)
        if result["wound_center"] is not None:
            circle = plt.Circle(result["wound_center"], result["wound_radius"],
                                fill=False, edgecolor="red", lw=1.5, ls="--")
            ax.add_patch(circle)
        ax.set_xlim(0, 100); ax.set_ylim(0, 100)
        ax.set_aspect("equal"); ax.set_title(label)
    plt.suptitle(
        f"{title}  |  recovery_time={result['recovery_time']}  "
        f"ratio={result['recovery_ratio']:.2f}  "
        f"wound_repop={result['wound_repop']:.2f}"
        if not np.isnan(result["wound_repop"]) else
        f"{title}  |  recovery_time={result['recovery_time']}  "
        f"ratio={result['recovery_ratio']:.2f}",
        fontsize=11)
    plt.tight_layout(); plt.show()


def visualize_sweep(patterns, fractions, sweep_ratios, sweep_times):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    colors = {"random": "steelblue", "clustered": "darkorange",
              "sector": "firebrick"}
    for ax, data, ylabel in zip(axes, [sweep_ratios, sweep_times],
                                 ["recovery_ratio", "recovery_time"]):
        for pattern in patterns:
            ax.plot(fractions, data[pattern], "o-",
                    color=colors[pattern], label=pattern)
        ax.set_xlabel("damage fraction"); ax.set_ylabel(ylabel)
        ax.grid(alpha=0.3); ax.legend()
    fig.suptitle("Brick 8 — Damage sweep")
    plt.tight_layout(); plt.show()


# ============================================================
# Validation Tests
# ============================================================

def test_geometry_clustered():
    """Clustered damage: victims are spatially closer than survivors."""
    np.random.seed(0)
    field = _patchy_field_factory(0)
    forager = _standard_forager_factory(field)
    exp = DamageExperiment(forager, field)
    exp.warm_up(200)
    assert forager.population() >= 5, "colony too small for test"
    damaged = exp.apply_damage("clustered", 0.3)
    survivors = forager.positions()
    center = damaged.mean(axis=0)
    d_dmg = np.hypot(damaged[:, 0] - center[0], damaged[:, 1] - center[1])
    d_surv = np.hypot(survivors[:, 0] - center[0], survivors[:, 1] - center[1])
    assert d_dmg.mean() < d_surv.mean(), "clustered damage not clustered"
    print(f"  PASS clustered geometry   mean d: dmg={d_dmg.mean():.1f} "
          f"surv={d_surv.mean():.1f}")


def test_geometry_sector():
    """Sector damage: victims' mean angle is near the target angle."""
    np.random.seed(0)
    field = _patchy_field_factory(0)
    forager = _standard_forager_factory(field)
    exp = DamageExperiment(forager, field)
    exp.warm_up(200)
    pre_pos = forager.positions()
    assert len(pre_pos) >= 5, "colony too small for test"
    centroid = pre_pos.mean(axis=0)
    damaged = exp.apply_damage("sector", 0.3, angle=0.0)
    dmg_angles = np.arctan2(damaged[:, 1] - centroid[1],
                             damaged[:, 0] - centroid[0])
    mean_angle = np.arctan2(np.sin(dmg_angles).mean(),
                             np.cos(dmg_angles).mean())
    assert abs(mean_angle) < 0.7, \
        f"damaged mean angle {mean_angle:.2f} not near 0.0"
    print(f"  PASS sector geometry      mean angle={mean_angle:.2f} (target 0)")


def test_full_stack_recovers():
    """Full stack heals from 30% random damage."""
    result = run_damage_recovery(
        _standard_forager_factory, _patchy_field_factory, seed=0,
        damage_pattern="random", damage_fraction=0.3,
        warm_up_steps=200, recovery_steps=400)
    assert result["pre_pop"] >= 5, f"colony too small: {result['pre_pop']}"
    assert result["recovery_time"] != np.inf, "never recovered"
    assert result["recovery_ratio"] > 0.6, \
        f"poor recovery: ratio={result['recovery_ratio']:.2f}"
    print(f"  PASS full stack recovers  {result['pre_pop']} -> "
          f"{result['post_damage_pop']} -> {result['final_pop']} "
          f"(t={result['recovery_time']})")


def test_frozen_branching_cannot_recover():
    """Freezing branch_prob at damage time: population cannot grow."""
    result = run_damage_recovery(
        _standard_forager_factory, _patchy_field_factory, seed=0,
        damage_pattern="random", damage_fraction=0.3,
        warm_up_steps=200, recovery_steps=400,
        freeze_branching_at_damage=True)
    assert result["recovery_time"] == np.inf, \
        f"unexpected recovery: {result['recovery_time']}"
    assert result["final_pop"] <= result["post_damage_pop"], \
        f"population grew without branching: " \
        f"{result['post_damage_pop']} -> {result['final_pop']}"
    print(f"  PASS frozen cannot heal   {result['pre_pop']} -> "
          f"{result['post_damage_pop']} -> {result['final_pop']}, no recovery")


def test_100_percent_damage_kills():
    """100% damage kills the colony; no recovery is possible."""
    result = run_damage_recovery(
        _standard_forager_factory, _patchy_field_factory, seed=0,
        damage_pattern="random", damage_fraction=1.0,
        warm_up_steps=200, recovery_steps=100)
    assert result["final_pop"] == 0
    assert result["recovery_ratio"] == 0.0
    assert result["recovery_time"] == np.inf
    print(f"  PASS 100% kills colony    final_pop=0, recovery_time=inf")


def test_wound_repopulation():
    """Full stack regrows agents into a clustered wound zone."""
    result = run_damage_recovery(
        _standard_forager_factory, _patchy_field_factory, seed=0,
        damage_pattern="clustered", damage_fraction=0.3,
        warm_up_steps=200, recovery_steps=350)
    assert not np.isnan(result["wound_repop"]), \
        "wound_repop not computed (clustered pattern should compute it)"
    assert result["wound_repop"] > 0.2, \
        f"colony did not regrow into wound: repop={result['wound_repop']:.2f}"
    print(f"  PASS wound repopulation   repop={result['wound_repop']:.2f} "
          f"(radius={result['wound_radius']:.1f})")


def test_determinism():
    """Same seed → identical metrics across runs."""
    a = run_damage_recovery(_standard_forager_factory, _patchy_field_factory,
                              seed=0, damage_pattern="clustered",
                              damage_fraction=0.3,
                              warm_up_steps=150, recovery_steps=100)
    b = run_damage_recovery(_standard_forager_factory, _patchy_field_factory,
                              seed=0, damage_pattern="clustered",
                              damage_fraction=0.3,
                              warm_up_steps=150, recovery_steps=100)
    assert a["final_pop"] == b["final_pop"]
    assert a["recovery_time"] == b["recovery_time"]
    assert a["recovery_ratio"] == b["recovery_ratio"]
    print(f"  PASS determinism          final_pop={a['final_pop']}, "
          f"t={a['recovery_time']}")


def test_sweep_runs():
    """Sweep over damage fractions runs without crashing."""
    for frac in [0.1, 0.3, 0.5]:
        result = run_damage_recovery(
            _standard_forager_factory, _patchy_field_factory, seed=0,
            damage_pattern="random", damage_fraction=frac,
            warm_up_steps=100, recovery_steps=100)
        assert np.isfinite(result["recovery_ratio"])
    print("  PASS sweep runs without error")


def test_interface_consistent():
    """DamageExperiment exposes the expected methods."""
    field = _patchy_field_factory(0)
    forager = _standard_forager_factory(field)
    exp = DamageExperiment(forager, field)
    for method in ("warm_up", "apply_damage", "heal"):
        assert hasattr(exp, method) and callable(getattr(exp, method))
    exp.warm_up(10)
    assert len(forager.positions()) > 0
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 68)
    print(" Brick 8 — Damage & Healing Validation")
    print("=" * 68)
    test_geometry_clustered()
    test_geometry_sector()
    test_full_stack_recovers()
    test_frozen_branching_cannot_recover()
    test_100_percent_damage_kills()
    test_wound_repopulation()
    test_determinism()
    test_sweep_runs()
    test_interface_consistent()
    print("=" * 68)
    print(" All tests passed.")
    print("=" * 68)


# ============================================================
# Demo
# ============================================================

def demo():
    # Story: clustered 30% damage with snapshots
    result = run_damage_recovery(
        _standard_forager_factory, _patchy_field_factory, seed=0,
        warm_up_steps=250, recovery_steps=350,
        damage_pattern="clustered", damage_fraction=0.3,
        return_snapshots=True)
    visualize_story(result, title="Brick 8 — clustered 30% damage")

    # Sweep: pattern × fraction
    patterns = ["random", "clustered", "sector"]
    fractions = [0.1, 0.3, 0.5, 0.7]
    sweep_ratios = {p: [] for p in patterns}
    sweep_times = {p: [] for p in patterns}
    for pattern in patterns:
        for frac in fractions:
            r = run_damage_recovery(
                _standard_forager_factory, _patchy_field_factory, seed=0,
                warm_up_steps=200, recovery_steps=250,
                damage_pattern=pattern, damage_fraction=frac)
            sweep_ratios[pattern].append(r["recovery_ratio"])
            sweep_times[pattern].append(
                r["recovery_time"] if np.isfinite(r["recovery_time"]) else 250)
    visualize_sweep(patterns, fractions, sweep_ratios, sweep_times)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
