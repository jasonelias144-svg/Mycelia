"""
brick7_assembly_baseline.py
===========================
Brick 7 of the artificial mycelial network architecture.

Assembles Bricks 1-6 behind a single `MyceliumForager` façade and
benchmarks it against two chemotactic baselines:

    SingleAgent         — Bricks 1+2  (walker, no memory)
    SingleAgentWithMemory — Bricks 1+2+3 (walker + structural memory)
    MyceliumForager      — Bricks 1-6 (full stack)

Benchmarks:
    gradient  — single source,         metric: distance-to-source  (lower = better)
    patchy    — scattered sources,      metric: total harvested     (higher = better)
    moving    — source moves,           metric: mean tracking dist   (lower = better)
    damage    — 30% of agents removed,  metric: post-damage harvest  (higher = better)

Dependency: brick1..brick6.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick5_transport_layer import TransportLayer
from brick6_spitzenkoerper_emulator import SpitzenkoerperEmulator


# ============================================================
# Dynamic field: supports moving sources + explicit consumption
# ============================================================

class DynamicField(NutrientField):
    """A NutrientField whose sources may move, with explicit
    consumption tracking (so we can read 'harvested' at any time)."""

    def __init__(self, width, height, resolution=1.0):
        super().__init__(width, height, resolution, initial=0.0)
        self._consumed = np.zeros_like(self.grid)
        self._sources = []

    def add_source(self, cx, cy, amplitude, sigma, vx=0.0, vy=0.0):
        self._sources.append(dict(cx=float(cx), cy=float(cy), amp=float(amplitude),
                                  sigma=float(sigma), vx=float(vx), vy=float(vy)))
        self._rebuild()

    def _rebuild(self):
        xs = np.arange(self.nx) * self.resolution
        ys = np.arange(self.ny) * self.resolution
        X, Y = np.meshgrid(xs, ys, indexing='ij')
        base = np.zeros_like(self.grid)
        for s in self._sources:
            base += s['amp'] * np.exp(
                -((X - s['cx'])**2 + (Y - s['cy'])**2) / (2 * s['sigma']**2))
        self.grid[:] = np.clip(base - self._consumed, 0.0, None)

    def consume(self, x, y, amount):
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        i0, j0 = int(np.floor(gx)), int(np.floor(gy))
        i1 = min(i0 + 1, self.nx - 1)
        j1 = min(j0 + 1, self.ny - 1)
        fx, fy = gx - i0, gy - j0
        for (i, j, w) in [(i0, j0, (1 - fx) * (1 - fy)),
                          (i1, j0, fx * (1 - fy)),
                          (i0, j1, (1 - fx) * fy),
                          (i1, j1, fx * fy)]:
            before = self.grid[i, j]
            take = min(amount * w, before)
            self.grid[i, j] = before - take
            self._consumed[i, j] += take

    def advance(self, dt=1.0):
        for s in self._sources:
            s['cx'] = float(np.clip(s['cx'] + s['vx'] * dt, 5, self.width - 5))
            s['cy'] = float(np.clip(s['cy'] + s['vy'] * dt, 5, self.height - 5))
        self._rebuild()

    def total_consumed(self):
        return float(self._consumed.sum())


# ============================================================
# Foragers (all share: step(field), positions(), population(),
#            apply_damage(fraction))
# ============================================================

class SingleAgent:
    """Bricks 1+2 only — a chemotactic walker."""

    def __init__(self, field, x=20, y=50, heading=0.0, initial_energy=0.9,
                 consumption_rate=0.005):
        ag = HyphalAgent(x, y, heading=heading, speed=0.5, noise=0.02,
                         consumption_rate=consumption_rate)
        self.reg = ViabilityRegulator(ag, initial_energy=initial_energy)

    def step(self, field, dt=1.0):
        self.reg.step(field, dt)

    def positions(self):
        return np.array([[self.reg.x, self.reg.y]])

    def population(self):
        return 0 if self.reg.dead else 1

    def apply_damage(self, fraction=0.3):
        if np.random.rand() < fraction:
            self.reg.integrity = 0.0
            self.reg.dead = True
            return 1
        return 0


class SingleAgentWithMemory:
    """Bricks 1+2+3 — adds structural memory, no branching/transport."""

    def __init__(self, field, x=20, y=50, heading=0.0, initial_energy=0.9,
                 consumption_rate=0.005):
        ag = HyphalAgent(x, y, heading=heading, speed=0.5, noise=0.02,
                         consumption_rate=consumption_rate)
        reg = ViabilityRegulator(ag, initial_energy=initial_energy)
        self.mem = StructuralMemory(reg)
        self.mem.agent_id = 0

    def step(self, field, dt=1.0):
        self.mem.step(field, dt)

    def positions(self):
        return np.array([[self.mem.x, self.mem.y]])

    def population(self):
        return 0 if self.mem.dead else 1

    def apply_damage(self, fraction=0.3):
        if np.random.rand() < fraction:
            self.mem.regulator.integrity = 0.0
            self.mem.regulator.dead = True
            return 1
        return 0


class MyceliumForager:
    """Full stack — Bricks 1-6 behind one interface."""

    def __init__(self, field, x=20, y=50, heading=0.0, initial_energy=0.9,
                 consumption_rate=0.004, branch_prob=0.04,
                 bias_threshold=0.25, max_population=200,
                 use_emulator=True):
        agent = HyphalAgent(x, y, heading=heading, speed=0.5, noise=0.02,
                            consumption_rate=consumption_rate)
        reg = ViabilityRegulator(agent, initial_energy=initial_energy)
        mem = StructuralMemory(reg)
        mem.agent_id = 0
        self.mycelium = Mycelium(mem, branch_prob=branch_prob,
                                 bias_threshold=bias_threshold,
                                 max_population=max_population)
        self.transport = TransportLayer(self.mycelium)
        self.stepper = (SpitzenkoerperEmulator(self.transport)
                        if use_emulator else self.transport)

    def step(self, field, dt=1.0):
        self.stepper.step(field, dt)

    def positions(self):
        if not self.mycelium.agents:
            return np.zeros((0, 2))
        return np.array([[a.x, a.y] for a in self.mycelium.agents])

    def population(self):
        return len(self.mycelium.agents)

    def apply_damage(self, fraction=0.3):
        n = len(self.mycelium.agents)
        if n == 0:
            return 0
        k = max(1, int(round(n * fraction)))
        victims = sorted(self.mycelium.agents,
                         key=lambda a: a.regulator.energy)[:k]
        for a in victims:
            a.regulator.integrity = 0.0
            a.regulator.dead = True
            self.mycelium.agents.remove(a)
            self.mycelium.dead_agents.append(a)
        return len(victims)


# ============================================================
# Benchmarks
# ============================================================

def bench_gradient(factory, seed, steps=200):
    """Single source. Lower distance-to-source is better."""
    np.random.seed(seed)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    forager = factory(field)
    for _ in range(steps):
        forager.step(field)
    pos = forager.positions()
    if len(pos) == 0:
        return 100.0
    return float(np.min(np.hypot(pos[:, 0] - 80, pos[:, 1] - 50)))


def bench_patchy(factory, seed, steps=400):
    """Scattered sources. Higher harvested is better."""
    np.random.seed(seed)
    field = DynamicField(100, 100)
    rng = np.random.RandomState(seed + 1000)
    for _ in range(10):
        field.add_source(rng.uniform(10, 90), rng.uniform(10, 90),
                         amplitude=8.0, sigma=5.0)
    forager = factory(field)
    for _ in range(steps):
        forager.step(field)
    return field.total_consumed()


def bench_moving(factory, seed, steps=300, track_window=100):
    """Source drifts left. Lower mean tracking distance is better."""
    np.random.seed(seed)
    field = DynamicField(100, 100)
    field.add_source(70, 50, amplitude=10.0, sigma=10.0, vx=-0.15, vy=0.0)
    forager = factory(field)
    dists = []
    for t in range(steps):
        forager.step(field)
        field.advance(1.0)
        if t >= steps - track_window:
            pos = forager.positions()
            if len(pos) > 0:
                s = field._sources[0]
                dists.append(float(np.min(
                    np.hypot(pos[:, 0] - s['cx'], pos[:, 1] - s['cy']))))
    return float(np.mean(dists)) if dists else 100.0


def bench_damage(factory, seed, pre_steps=200, post_steps=200,
                 damage_fraction=0.3):
    """Establish a colony, remove a fraction of agents, then
    measure post-damage harvest. Higher is better (more resilient)."""
    np.random.seed(seed)
    field = DynamicField(100, 100)
    rng = np.random.RandomState(seed + 2000)
    for _ in range(8):
        field.add_source(rng.uniform(10, 90), rng.uniform(10, 90),
                         amplitude=8.0, sigma=6.0)
    forager = factory(field)
    for _ in range(pre_steps):
        forager.step(field)
    pre_harvested = field.total_consumed()
    forager.apply_damage(damage_fraction)
    for _ in range(post_steps):
        forager.step(field)
    return field.total_consumed() - pre_harvested


BENCHMARKS = {
    "gradient": (bench_gradient, "lower"),
    "patchy":   (bench_patchy,   "higher"),
    "moving":   (bench_moving,   "lower"),
    "damage":   (bench_damage,   "higher"),
}


# ============================================================
# Suite runner
# ============================================================

def run_suite(seeds=range(5)):
    variants = [
        ("SingleAgent",         lambda f: SingleAgent(f)),
        ("MemoryOnly",          lambda f: SingleAgentWithMemory(f)),
        ("Mycelium",            lambda f: MyceliumForager(f)),
        ("Mycelium (no branch)", lambda f: MyceliumForager(f, branch_prob=0.0)),
    ]
    results = {}
    for bname, (bfn, direction) in BENCHMARKS.items():
        for vname, vfactory in variants:
            if bname == "damage" and vname == "MemoryOnly":
                # optional: skip memory-only in damage (ambiguous semantics)
                pass
            vals = np.array([bfn(vfactory, s) for s in seeds], dtype=float)
            results[(bname, vname)] = vals
    return results, [v[0] for v in variants]


def summarize(results, variant_names, seed_count):
    print("=" * 78)
    print(f" Brick 7 — Benchmark Suite ({seed_count} seeds per cell)")
    print("=" * 78)
    for bname, (_, direction) in BENCHMARKS.items():
        arrow = "↓" if direction == "lower" else "↑"
        print(f"\n  {bname.upper():8s}  ({arrow} better)")
        print(f"  {'variant':22s} {'mean':>8s} {'std':>8s} {'median':>8s}")
        for vname in variant_names:
            vals = results[(bname, vname)]
            print(f"  {vname:22s} {vals.mean():>8.3f} {vals.std():>8.3f} "
                  f"{np.median(vals):>8.3f}")
    print("=" * 78)


# ============================================================
# Visualization
# ============================================================

def visualize_suite(results, variant_names):
    fig, axes = plt.subplots(2, 2, figsize=(13, 10))
    order = ["SingleAgent", "MemoryOnly", "Mycelium", "Mycelium (no branch)"]
    colors = {"SingleAgent": "steelblue",
              "MemoryOnly": "seagreen",
              "Mycelium": "darkorange",
              "Mycelium (no branch)": "firebrick"}
    for ax, (bname, (_, direction)) in zip(axes.flat, BENCHMARKS.items()):
        means, errs, labels, cols = [], [], [], []
        for vname in order:
            vals = results[(bname, vname)]
            means.append(vals.mean())
            errs.append(vals.std())
            labels.append(vname)
            cols.append(colors[vname])
        x = np.arange(len(labels))
        ax.bar(x, means, yerr=errs, capsize=4, color=cols, alpha=0.85)
        ax.set_xticks(x)
        ax.set_xticklabels([l.replace(" ", "\n") for l in labels], fontsize=9)
        arrow = "↓ lower is better" if direction == "lower" else "↑ higher is better"
        ax.set_title(f"{bname}  ({arrow})")
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("Brick 7 — Chemotactic baselines vs. mycelial architecture",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


# ============================================================
# Validation Tests
# ============================================================

def test_interface_consistency():
    """All three foragers expose the same minimal interface."""
    np.random.seed(0)
    field = NutrientField(60, 60, initial=1.0)
    for ctor in (lambda f: SingleAgent(f),
                 lambda f: SingleAgentWithMemory(f),
                 lambda f: MyceliumForager(f)):
        f = ctor(field)
        assert hasattr(f, "step") and callable(f.step)
        assert hasattr(f, "positions") and callable(f.positions)
        assert hasattr(f, "population") and callable(f.population)
        assert hasattr(f, "apply_damage") and callable(f.apply_damage)
        p = f.positions()
        assert p.shape == (1, 2), f"positions shape {p.shape}"
        assert f.population() == 1
        f.step(field)
        assert f.positions().shape == (1, 2)
    print("  PASS interface consistency")


def test_determinism():
    """Same seed, same benchmark result — twice."""
    v1 = bench_gradient(lambda f: MyceliumForager(f), seed=0)
    v2 = bench_gradient(lambda f: MyceliumForager(f), seed=0)
    assert abs(v1 - v2) < 1e-12, f"nondeterministic: {v1} vs {v2}"
    print(f"  PASS determinism          {v1:.3f} == {v2:.3f}")


def test_singleton_equivalence():
    """MyceliumForager (no branch, no emulator, singleton) behaves like
    SingleAgentWithMemory — proves the façade is a pure wrapper."""
    np.random.seed(0)
    field1 = NutrientField(100, 100, initial=0.0)
    field1.add_gaussian(70, 50, amplitude=10.0, sigma=15.0)
    field2 = NutrientField(100, 100, initial=0.0)
    field2.add_gaussian(70, 50, amplitude=10.0, sigma=15.0)

    mem = SingleAgentWithMemory(field1, x=20, y=50)
    my = MyceliumForager(field2, x=20, y=50, branch_prob=0.0,
                         use_emulator=False)
    for _ in range(100):
        mem.step(field1)
        my.step(field2)
    assert abs(mem.mem.x - my.mycelium.agents[0].x) < 1e-9
    assert abs(mem.mem.y - my.mycelium.agents[0].y) < 1e-9
    print(f"  PASS singleton equivalence mem=({mem.mem.x:.2f},{mem.mem.y:.2f})"
          f"  my=({my.mycelium.agents[0].x:.2f},{my.mycelium.agents[0].y:.2f})")


def test_damage_reduces_population():
    """apply_damage(0.3) on a mycelium must reduce population by ~30%."""
    np.random.seed(0)
    field = DynamicField(100, 100)
    rng = np.random.RandomState(0)
    for _ in range(10):
        field.add_source(rng.uniform(10, 90), rng.uniform(10, 90),
                         amplitude=8.0, sigma=6.0)
    my = MyceliumForager(field, x=50, y=50, branch_prob=0.10,
                         max_population=100)
    for _ in range(250):
        my.step(field)
    pre = my.population()
    assert pre >= 5, f"not enough agents for test: pop={pre}"
    removed = my.apply_damage(0.3)
    post = my.population()
    assert post == pre - removed
    assert removed >= max(1, int(round(0.3 * pre)) - 1), \
        f"removed too few: {removed} of {pre}"
    print(f"  PASS damage reduces pop   {pre} -> {post} (removed {removed})")


def test_singleton_damage_stochastic():
    """Singleton is killed on average ~30% of seeds."""
    hits = 0
    for seed in range(50):
        np.random.seed(seed)
        field = NutrientField(100, 100, initial=1.0)
        f = SingleAgent(field)
        hits += f.apply_damage(0.3)
    rate = hits / 50
    assert 0.15 < rate < 0.50, f"damage rate {rate:.2f} too far from 0.30"
    print(f"  PASS singleton damage     rate={rate:.2f} (~0.30)")


def test_dynamic_field_consumption():
    """DynamicField records consumption through source moves."""
    np.random.seed(0)
    field = DynamicField(100, 100)
    field.add_source(50, 50, amplitude=10.0, sigma=10.0)
    n0 = field.total_consumed()
    field.consume(50, 50, 1.0)
    n1 = field.total_consumed()
    assert abs((n1 - n0) - 1.0) < 0.5, f"consumed {n1 - n0:.3f} != ~1.0"
    for _ in range(10):
        field.advance(1.0)
    n2 = field.total_consumed()
    assert abs(n2 - n1) < 1e-9, f"advance changed consumption: {n1:.3f} -> {n2:.3f}"
    print(f"  PASS dynamic field        consumed={n1:.2f} preserved through moves")


def test_mycelium_branches_in_rich_field():
    """Full stack generates > 1 agent in a rich patchy field."""
    np.random.seed(0)
    field = DynamicField(100, 100)
    rng = np.random.RandomState(0)
    for _ in range(12):
        field.add_source(rng.uniform(10, 90), rng.uniform(10, 90),
                         amplitude=8.0, sigma=6.0)
    my = MyceliumForager(field, x=50, y=50, branch_prob=0.06,
                         bias_threshold=0.20, max_population=100)
    for _ in range(300):
        my.step(field)
    assert my.mycelium.total_born > 1, \
        f"no branching occurred: born={my.mycelium.total_born}"
    print(f"  PASS branching in rich    born={my.mycelium.total_born} "
          f"live={my.population()}")


def test_full_stack_solves_gradient():
    """The composed façade still chemotaxes cleanly."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    my = MyceliumForager(field, x=20, y=50, branch_prob=0.0)
    for _ in range(200):
        my.step(field)
    x = my.mycelium.agents[0].x
    assert x > 40, f"failed to climb: x={x:.1f}"
    print(f"  PASS gradient chemotaxis  x={x:.1f}")


def test_benchmarks_produce_finite_numbers():
    """All benchmarks produce finite metrics on all foragers."""
    for bname, (bfn, _) in BENCHMARKS.items():
        for vname, vctor in [("SingleAgent", lambda f: SingleAgent(f)),
                             ("MemoryOnly", lambda f: SingleAgentWithMemory(f)),
                             ("Mycelium", lambda f: MyceliumForager(f))]:
            if bname == "damage" and vname == "MemoryOnly":
                continue
            val = bfn(vctor, seed=0)
            assert np.isfinite(val), f"{bname}/{vname} returned {val}"
    print("  PASS all benchmarks finite")


def run_all_tests():
    print("=" * 68)
    print(" Brick 7 — Assembly & Baseline Validation")
    print("=" * 68)
    test_interface_consistency()
    test_determinism()
    test_singleton_equivalence()
    test_damage_reduces_population()
    test_singleton_damage_stochastic()
    test_dynamic_field_consumption()
    test_mycelium_branches_in_rich_field()
    test_full_stack_solves_gradient()
    test_benchmarks_produce_finite_numbers()
    print("=" * 68)
    print(" All tests passed.")
    print("=" * 68)


# ============================================================
# Demo
# ============================================================

def demo(seeds=range(3)):
    results, vnames = run_suite(seeds=seeds)
    summarize(results, vnames, len(list(seeds)))
    visualize_suite(results, vnames)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize the benchmark suite
