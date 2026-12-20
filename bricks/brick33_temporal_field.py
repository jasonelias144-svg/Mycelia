"""
brick33_temporal_field.py
=========================
Brick 33 of the artificial mycelial network architecture.

Temporal dynamics: a TemporalField wraps TerrainField and adds
time-varying behavior:

  - step_time(dt)      — advance time, apply all temporal effects
  - seasonal           — per-resource sample multiplier oscillating
                          with sin(2π*time/period + phase)
  - regeneration       — pull consumed resource toward baseline
                          (one-way: only regrows, doesn't remove excess)
  - moving sources     — sources that drift with velocity (vx, vy)
  - stochastic         — random gaussian additions at rate*dt

Mechanisms:
  - Regeneration: grid += max(0, (baseline - grid) * alpha),
                   alpha = min(1.0, rate*dt)
  - Moving source: grid += (new_gauss - old_gauss), clip at 0
  - Seasonal:      sample(x, y, r) *= seasonal_factor(r, time)
  - Stochastic:    per step_time, Poisson(rate*dt) random events

Backward compat: no modes enabled = static TerrainField (default
factor=1.0, no regeneration, no moving sources, no stochastic).

Dependency: brick1, brick31, brick32.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick32_terrain_field import TerrainField


# ============================================================
# Brick 33: TemporalField
# ============================================================

class TemporalField(TerrainField):
    """TerrainField + temporal dynamics."""

    def __init__(self, width, height, resolution=1.0, resources=None,
                 initial=0.0, initial_terrain=1.0):
        super().__init__(width, height, resolution, resources=resources,
                         initial=initial, initial_terrain=initial_terrain)
        self._time = 0.0
        self._seasons = {}           # resource -> (period, amplitude, phase)
        self._regen = {}             # resource -> (baseline, rate)
        self._moving_sources = []    # list of source dicts
        self._stochastic = {}        # resource -> (rate, mag_std, rng)
        self._next_source_id = 0

    # --------------------------------------------------------
    # Time property
    # --------------------------------------------------------
    @property
    def time(self):
        return self._time

    # --------------------------------------------------------
    # Main temporal step
    # --------------------------------------------------------
    def step_time(self, dt=1.0):
        """Advance time by `dt`.  Apply all enabled temporal effects."""
        self._time += dt
        self._apply_regeneration(dt)
        self._move_moving_sources(dt)
        self._apply_stochastic(dt)

    def _apply_regeneration(self, dt):
        for r, (baseline, rate) in self._regen.items():
            field = self._fields[r]
            if baseline.shape != field.grid.shape:
                continue
            alpha = min(1.0, rate * dt)
            # One-way: only regrow up toward baseline, never remove excess
            deficit = np.maximum(0.0, baseline - field.grid)
            field.grid += deficit * alpha

    def _move_moving_sources(self, dt):
        for src in self._moving_sources:
            field = self._fields[src["resource"]]
            cx_old, cy_old = src["cx"], src["cy"]
            cx_new = cx_old + src["vx"] * dt
            cy_new = cy_old + src["vy"] * dt
            xs = np.arange(field.nx) * field.resolution
            ys = np.arange(field.ny) * field.resolution
            X, Y = np.meshgrid(xs, ys, indexing='ij')
            old_g = src["amp"] * np.exp(
                -((X - cx_old)**2 + (Y - cy_old)**2) /
                (2 * src["sigma"]**2))
            new_g = src["amp"] * np.exp(
                -((X - cx_new)**2 + (Y - cy_new)**2) /
                (2 * src["sigma"]**2))
            field.grid += (new_g - old_g)
            field.grid = np.clip(field.grid, 0.0, None)
            src["cx"] = cx_new
            src["cy"] = cy_new

    def _apply_stochastic(self, dt):
        for r, (rate, mag_std, rng) in self._stochastic.items():
            expected = rate * dt
            if expected >= 1.0:
                n_events = int(expected)
            elif rng.random() < expected:
                n_events = 1
            else:
                n_events = 0
            for _ in range(n_events):
                field = self._fields[r]
                x = rng.uniform(0, self.width)
                y = rng.uniform(0, self.height)
                magnitude = max(0.0, rng.normal(0, mag_std))
                field.add_gaussian(x, y, amplitude=magnitude, sigma=5.0)

    # --------------------------------------------------------
    # Seasonal API
    # --------------------------------------------------------
    def set_season(self, resource, period, amplitude, phase=0.0):
        """Set seasonal oscillation for a resource.

        sample(x, y, resource) is multiplied by:
            1 + amplitude * sin(2π*time/period + phase)
        """
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        if period <= 0:
            raise ValueError("period must be > 0")
        self._seasons[resource] = (float(period), float(amplitude),
                                    float(phase))

    def clear_season(self, resource):
        self._seasons.pop(resource, None)

    def seasonal_factor(self, resource):
        """Current seasonal multiplier for `resource` (1.0 if no season)."""
        if resource not in self._seasons:
            return 1.0
        period, amplitude, phase = self._seasons[resource]
        return float(1.0 + amplitude * np.sin(
            2 * np.pi * self._time / period + phase))

    # --------------------------------------------------------
    # Regeneration API
    # --------------------------------------------------------
    def enable_regeneration(self, resource, rate=0.01, baseline_grid=None):
        """Enable one-way regeneration: consumed resource regrows
        toward baseline at `rate` per unit time."""
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        if baseline_grid is None:
            baseline_grid = self._fields[resource].grid.copy()
        self._regen[resource] = (baseline_grid, float(rate))

    def disable_regeneration(self, resource):
        self._regen.pop(resource, None)

    # --------------------------------------------------------
    # Moving sources API
    # --------------------------------------------------------
    def add_moving_source(self, cx, cy, amplitude, sigma, vx, vy,
                           resource):
        """Add a source that moves with velocity (vx, vy) per unit time."""
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        self._fields[resource].add_gaussian(cx, cy, amplitude, sigma)
        src = {
            "id": self._next_source_id,
            "resource": resource,
            "cx": float(cx), "cy": float(cy),
            "amp": float(amplitude),
            "sigma": float(sigma),
            "vx": float(vx), "vy": float(vy),
        }
        self._next_source_id += 1
        self._moving_sources.append(src)
        return src["id"]

    def moving_source_position(self, source_id):
        for src in self._moving_sources:
            if src["id"] == source_id:
                return (src["cx"], src["cy"])
        return None

    # --------------------------------------------------------
    # Stochastic API
    # --------------------------------------------------------
    def add_stochastic(self, resource, rate_per_unit_time, magnitude_std,
                        seed=None):
        """Enable stochastic random additions at `rate*dt` events/step."""
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        rng = np.random.RandomState(seed) if seed is not None else np.random
        self._stochastic[resource] = (float(rate_per_unit_time),
                                        float(magnitude_std), rng)

    def clear_stochastic(self, resource):
        self._stochastic.pop(resource, None)

    # --------------------------------------------------------
    # Sampling (terrain × seasonal)
    # --------------------------------------------------------
    def sample(self, x, y, resource=None):
        if resource is None:
            return sum(self.sample(x, y, r) for r in self.resources)
        base = super().sample(x, y, resource)
        return base * self.seasonal_factor(resource)

    def sample_all(self, x, y):
        return {r: self.sample(x, y, r) for r in self.resources}


# ============================================================
# Validation Tests
# ============================================================

def test_default_static():
    """No temporal modes → step_time has no effect."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    s0 = f.sample(50, 50, "carbon")
    for _ in range(100):
        f.step_time(dt=1.0)
    s1 = f.sample(50, 50, "carbon")
    assert abs(s0 - s1) < 1e-9, f"static changed: {s0} -> {s1}"
    print(f"  PASS default static       sample unchanged after 100 steps")


def test_time_advances():
    """step_time increments time."""
    f = TemporalField(100, 100)
    assert f.time == 0.0
    f.step_time(dt=2.5)
    assert abs(f.time - 2.5) < 1e-9
    f.step_time(dt=3.0)
    assert abs(f.time - 5.5) < 1e-9
    print(f"  PASS time advances        t={f.time}")


def test_seasonal_factor_formula():
    """seasonal_factor matches formula at various t."""
    f = TemporalField(100, 100)
    f.set_season("carbon", period=50, amplitude=0.5, phase=0.0)
    # t=0: 1 + 0.5*sin(0) = 1.0
    assert abs(f.seasonal_factor("carbon") - 1.0) < 1e-9
    f.step_time(dt=12.5)   # period/4
    # 1 + 0.5*sin(π/2) = 1.5
    assert abs(f.seasonal_factor("carbon") - 1.5) < 1e-6
    f.step_time(dt=12.5)   # period/2
    # 1 + 0.5*sin(π) = 1.0
    assert abs(f.seasonal_factor("carbon") - 1.0) < 1e-6
    print(f"  PASS season formula       factors verified")


def test_seasonal_sample_oscillates():
    """sample oscillates with seasonal factor."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.set_season("carbon", period=20, amplitude=0.5, phase=0.0)
    s0 = f.sample(50, 50, "carbon")   # 10 * 1.0 = 10
    f.step_time(dt=5.0)   # period/4
    s1 = f.sample(50, 50, "carbon")   # 10 * 1.5 = 15
    f.step_time(dt=5.0)   # period/2
    s2 = f.sample(50, 50, "carbon")   # 10 * 1.0 = 10
    f.step_time(dt=5.0)   # 3*period/4
    s3 = f.sample(50, 50, "carbon")   # 10 * 0.5 = 5
    assert abs(s0 - 10.0) < 1e-6
    assert abs(s1 - 15.0) < 1e-6
    assert abs(s2 - 10.0) < 1e-6
    assert abs(s3 - 5.0) < 1e-6
    print(f"  PASS sample oscillates   {s0:.1f} -> {s1:.1f} -> {s2:.1f} -> {s3:.1f}")


def test_seasonal_period_returns():
    """Sample returns to initial value after one full period."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.set_season("carbon", period=50, amplitude=0.5, phase=0.0)
    s0 = f.sample(50, 50, "carbon")
    f.step_time(dt=50.0)
    s1 = f.sample(50, 50, "carbon")
    assert abs(s0 - s1) < 1e-6, f"didn't return: {s0} vs {s1}"
    print(f"  PASS period returns      {s0:.3f} == {s1:.3f}")


def test_seasonal_multiple_resources():
    """Different periods for carbon vs nitrogen."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="nitrogen")
    f.set_season("carbon", period=20, amplitude=0.5, phase=0.0)
    f.set_season("nitrogen", period=40, amplitude=0.5, phase=0.0)
    f.step_time(dt=5.0)   # carbon at period/4 (peak), nitrogen at 1/8
    c = f.sample(50, 50, "carbon")
    n = f.sample(50, 50, "nitrogen")
    assert c > n, f"carbon {c:.2f} not > nitrogen {n:.2f} at t=5"
    print(f"  PASS different periods   C={c:.2f}, N={n:.2f}")


def test_seasonal_does_not_affect_raw():
    """raw_sample ignores seasonal."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.set_season("carbon", period=20, amplitude=0.5, phase=0.0)
    f.step_time(dt=5.0)   # factor=1.5
    raw = f.raw_sample(50, 50, "carbon")
    assert abs(raw - 10.0) < 1e-6, f"raw changed: {raw}"
    print(f"  PASS seasonal raw safe   raw={raw:.2f}")


def test_regeneration_restores():
    """Consumed resource regrows toward baseline."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.enable_regeneration("carbon", rate=0.1)  # baseline = 10.0
    # Consume aggressively
    for _ in range(50):
        f.consume(50, 50, 0.5, resource="carbon")
    depleted = f.sample(50, 50, "carbon")
    assert depleted < 2.0, f"not depleted enough: {depleted}"
    # Regenerate for 10 time units at rate 0.1 → alpha = 1.0 → full restore
    f.step_time(dt=10.0)
    restored = f.sample(50, 50, "carbon")
    assert restored > 8.0, f"not restored: {restored}"
    print(f"  PASS regeneration        {depleted:.2f} -> {restored:.2f}")


def test_regeneration_rate_controls_speed():
    """Higher rate = faster regrowth."""
    def run(rate):
        f = TemporalField(100, 100)
        f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
        f.enable_regeneration("carbon", rate=rate)
        for _ in range(50):
            f.consume(50, 50, 0.5, resource="carbon")
        f.step_time(dt=1.0)
        return f.sample(50, 50, "carbon")

    low = run(0.01)
    high = run(0.5)
    assert high > low, f"high {high:.2f} not > low {low:.2f}"
    print(f"  PASS rate controls        low={low:.2f} high={high:.2f}")


def test_regeneration_zero_rate():
    """rate=0 → no regrowth."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.enable_regeneration("carbon", rate=0.0)
    for _ in range(50):
        f.consume(50, 50, 0.5, resource="carbon")
    depleted = f.sample(50, 50, "carbon")
    f.step_time(dt=100.0)
    still = f.sample(50, 50, "carbon")
    assert abs(depleted - still) < 1e-9, \
        f"zero rate regenerated: {depleted:.2f} -> {still:.2f}"
    print(f"  PASS zero rate           no change: {depleted:.2f}")


def test_regeneration_oneway():
    """Regeneration doesn't remove excess above baseline."""
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.enable_regeneration("carbon", rate=0.5)
    # Add extra resource above baseline
    f.add_gaussian(50, 50, amplitude=5.0, sigma=5.0, resource="carbon")
    above = f.sample(50, 50, "carbon")
    assert above > 12.0
    # Regenerate — shouldn't pull back down
    f.step_time(dt=5.0)
    after = f.sample(50, 50, "carbon")
    assert after >= above - 0.1, \
        f"excess removed: {above:.2f} -> {after:.2f}"
    print(f"  PASS one-way regen       {above:.2f} -> {after:.2f} (preserved)")


def test_moving_source_moves():
    """Moving source position updates on step_time."""
    f = TemporalField(100, 100)
    src_id = f.add_moving_source(50, 50, amplitude=10.0, sigma=10.0,
                                  vx=0.5, vy=0.0, resource="carbon")
    pos0 = f.moving_source_position(src_id)
    assert pos0 == (50.0, 50.0)
    f.step_time(dt=10.0)
    pos1 = f.moving_source_position(src_id)
    assert abs(pos1[0] - 55.0) < 1e-6, f"pos1={pos1}"
    assert abs(pos1[1] - 50.0) < 1e-6
    print(f"  PASS source moves        (50,50) -> {pos1}")


def test_moving_source_sample_shifts():
    """Sample at old position decreases; new position increases."""
    f = TemporalField(100, 100)
    f.add_moving_source(50, 50, amplitude=10.0, sigma=10.0,
                         vx=0.5, vy=0.0, resource="carbon")
    s_at_50_before = f.sample(50, 50, "carbon")
    s_at_55_before = f.sample(55, 50, "carbon")
    f.step_time(dt=10.0)   # source now at 55
    s_at_50_after = f.sample(50, 50, "carbon")
    s_at_55_after = f.sample(55, 50, "carbon")
    assert s_at_50_after < s_at_50_before - 0.5, \
        f"old position unchanged: {s_at_50_before:.2f} -> {s_at_50_after:.2f}"
    assert s_at_55_after > s_at_55_before + 0.5, \
        f"new position unchanged: {s_at_55_before:.2f} -> {s_at_55_after:.2f}"
    print(f"  PASS sample shifts       old pos: {s_at_50_before:.1f}->"
          f"{s_at_50_after:.1f}, new pos: {s_at_55_before:.1f}->"
          f"{s_at_55_after:.1f}")


def test_stochastic_adds_events():
    """Stochastic events add nutrient."""
    f = TemporalField(100, 100)
    total_before = f.total("carbon")
    f.add_stochastic("carbon", rate_per_unit_time=5.0, magnitude_std=1.0,
                      seed=0)
    f.step_time(dt=1.0)
    total_after = f.total("carbon")
    assert total_after > total_before, \
        f"no stochastic added: {total_before} -> {total_after}"
    print(f"  PASS stochastic adds     total {total_before:.2f} -> "
          f"{total_after:.2f}")


def test_stochastic_deterministic():
    """Same seed → same stochastic events."""
    def run():
        f = TemporalField(100, 100)
        f.add_stochastic("carbon", rate_per_unit_time=3.0, magnitude_std=1.0,
                          seed=42)
        f.step_time(dt=5.0)
        return round(f.total("carbon"), 6)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS stochastic det       total={r1}")


def test_backward_compat_terrain():
    """No temporal modes → identical to TerrainField."""
    f1 = TemporalField(100, 100)
    f2 = TerrainField(100, 100)
    for f in (f1, f2):
        f.add_gaussian(50, 50, amplitude=5.0, sigma=10.0, resource="carbon")
        f.add_barrier_segment(30, 30, 30, 70, thickness=3.0)
    # Compare samples
    for (x, y) in [(50, 50), (30, 50), (20, 50), (70, 70)]:
        s1 = f1.sample(x, y, "carbon")
        s2 = f2.sample(x, y, "carbon")
        assert abs(s1 - s2) < 1e-9, f"mismatch at ({x},{y}): {s1} vs {s2}"
    print("  PASS backward compat     samples identical to TerrainField")


def test_backward_compat_agent():
    """Brick 1 agent on TemporalField (no modes) behaves like TerrainField."""
    np.random.seed(0)
    f1 = TemporalField(100, 100)
    f2 = TerrainField(100, 100)
    for f in (f1, f2):
        f.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    a1 = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.0,
                      consumption_rate=0.005)
    a2 = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.0,
                      consumption_rate=0.005)
    for _ in range(200):
        a1.step(f1)
        a2.step(f2)
    assert abs(a1.x - a2.x) < 0.5
    print(f"  PASS agent compat       x: {a1.x:.2f} vs {a2.x:.2f}")


def test_determinism():
    """Same setup → same temporal samples."""
    def run():
        f = TemporalField(100, 100)
        f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
        f.set_season("carbon", period=20, amplitude=0.3, phase=0.0)
        f.enable_regeneration("carbon", rate=0.1)
        f.step_time(dt=5.0)
        f.consume(50, 50, 2.0, resource="carbon")
        f.step_time(dt=3.0)
        return round(f.sample(50, 50, "carbon"), 6)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism         {r1}")


def test_interface_consistent():
    """Expected methods present."""
    f = TemporalField(100, 100)
    for m in ("step_time", "set_season", "clear_season", "seasonal_factor",
              "enable_regeneration", "disable_regeneration",
              "add_moving_source", "moving_source_position",
              "add_stochastic", "clear_stochastic",
              "sample", "sample_all", "raw_sample"):
        assert hasattr(f, m) and callable(getattr(f, m)), f"missing {m}"
    for attr in ("time", "width", "height", "resolution", "resources"):
        assert hasattr(f, attr), f"missing {attr}"
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 33 — Temporal Dynamics Validation")
    print("=" * 72)
    test_default_static()
    test_time_advances()
    test_seasonal_factor_formula()
    test_seasonal_sample_oscillates()
    test_seasonal_period_returns()
    test_seasonal_multiple_resources()
    test_seasonal_does_not_affect_raw()
    test_regeneration_restores()
    test_regeneration_rate_controls_speed()
    test_regeneration_zero_rate()
    test_regeneration_oneway()
    test_moving_source_moves()
    test_moving_source_sample_shifts()
    test_stochastic_adds_events()
    test_stochastic_deterministic()
    test_backward_compat_terrain()
    test_backward_compat_agent()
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
    Left:  seasonal oscillation of carbon and nitrogen (different periods)
    Right: moving source tracked by an agent
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: seasonal oscillation
    ax = axes[0]
    f = TemporalField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="nitrogen")
    f.set_season("carbon", period=50, amplitude=0.5, phase=0.0)
    f.set_season("nitrogen", period=100, amplitude=0.5, phase=0.0)

    times = np.linspace(0, 200, 201)
    carbon_samples = []
    nitrogen_samples = []
    for t in times:
        carbon_samples.append(f.sample(50, 50, "carbon"))
        nitrogen_samples.append(f.sample(50, 50, "nitrogen"))
        f.step_time(dt=1.0)

    ax.plot(times, carbon_samples, lw=2, color="darkorange",
             label="carbon (period 50)")
    ax.plot(times, nitrogen_samples, lw=2, color="seagreen",
             label="nitrogen (period 100)")
    ax.axhline(10.0, color="gray", ls=":", label="baseline (10.0)")
    ax.set_xlabel("time")
    ax.set_ylabel("sample at (50, 50)")
    ax.set_title("Seasonal oscillation\n"
                  "(different periods per resource)")
    ax.legend(fontsize=9); ax.grid(alpha=0.3)

    # Panel 2: moving source tracked by agent
    ax2 = axes[1]
    np.random.seed(0)
    f2 = TemporalField(100, 100)
    src_id = f2.add_moving_source(20, 50, amplitude=10.0, sigma=10.0,
                                    vx=0.2, vy=0.0, resource="carbon")
    agent = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.05,
                          consumption_rate=0.003)

    source_positions = []
    agent_positions = []
    for _ in range(200):
        agent.step(f2)
        f2.step_time(dt=1.0)
        pos = f2.moving_source_position(src_id)
        source_positions.append(pos)
        agent_positions.append((agent.x, agent.y))

    source_positions = np.array(source_positions)
    agent_positions = np.array(agent_positions)

    ax2.plot(source_positions[:, 0], source_positions[:, 1],
              "o-", color="darkorange", lw=2, alpha=0.5,
              label="source (moving)")
    ax2.plot(agent_positions[:, 0], agent_positions[:, 1],
              color="steelblue", lw=2, alpha=0.8, label="agent (tracking)")
    ax2.scatter([source_positions[0, 0]], [source_positions[0, 1]],
                 color="darkorange", s=100, edgecolors="k",
                 zorder=5, label="start")
    ax2.scatter([source_positions[-1, 0]], [source_positions[-1, 1]],
                 color="darkorange", s=100, edgecolors="k",
                 marker="*", zorder=5, label="end source")
    ax2.scatter([agent_positions[-1, 0]], [agent_positions[-1, 1]],
                 color="steelblue", s=100, edgecolors="k",
                 zorder=5, label="end agent")
    ax2.set_xlim(0, 100); ax2.set_ylim(0, 100)
    ax2.set_aspect("equal")
    ax2.set_title(f"Moving source tracked by agent\n"
                   f"final distance = "
                   f"{np.hypot(agent_positions[-1,0] - source_positions[-1,0], agent_positions[-1,1] - source_positions[-1,1]):.1f}")
    ax2.set_xlabel("x"); ax2.set_ylabel("y")
    ax2.legend(fontsize=8, loc="upper left")
    ax2.grid(alpha=0.3)

    plt.suptitle("Brick 33 — Temporal Dynamics", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
