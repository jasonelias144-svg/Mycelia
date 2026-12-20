"""
brick3_structural_memory.py
===========================
Brick 3 of the artificial mycelial network architecture.

Wraps a ViabilityRegulator (Brick 2) with two structural memory
mechanisms inspired by Šekrst (2026):

  (A) Directional regrowth — a per-sensor-angle bias that is
      reinforced when turning in that direction increased sensed
      nutrient, and punished when it decreased it. Non-representational:
      the bias lives in the agent's response function, not in a map.

  (B) Stress priming — a scalar in [0, 1] that accumulates each
      time the agent enters stress, and shifts the viability band
      thresholds so a previously-stressed agent conserves earlier.

Dependency: brick1_hyphal_agent.py, brick2_viability_regulator.py.

Interface hooks for future bricks:
  [BRICK 4] branch_bias (driven by directional_bias + surplus) marks
            where to fork; stress_priming biases branch depth
  [BRICK 5] directional_bias is per-agent, inherited along transport
  [BRICK 6] biased sensing is the substrate for Spitzenkörper persistence
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator


# ============================================================
# Brick 3: Structural Memory
# ============================================================

class StructuralMemory:
    """Non-representational memory layer wrapping a ViabilityRegulator."""

    def __init__(
        self,
        regulator: ViabilityRegulator,
        # directional regrowth
        bias_gain: float = 0.05,
        bias_max: float = 1.0,
        bias_decay: float = 0.99,
        delta_threshold: float = 1e-4,
        # stress priming
        priming_gain: float = 0.3,
        priming_decay: float = 0.9999,
        priming_band_shift: float = 0.20,
        priming_critical_shift: float = 0.10,
    ):
        self.regulator = regulator
        self.agent = regulator.agent

        self.bias_gain = bias_gain
        self.bias_max = bias_max
        self.bias_decay = bias_decay
        self.delta_threshold = delta_threshold

        self.priming_gain = priming_gain
        self.priming_decay = priming_decay
        self.priming_band_shift = priming_band_shift
        self.priming_critical_shift = priming_critical_shift

        # --- directional bias state ---
        self.sensor_angles = np.asarray(self.agent.sensor_angles)
        self.directional_bias = np.zeros_like(self.sensor_angles)

        # --- stress priming state ---
        self.stress_priming = 0.0
        self._in_stress = False

        # snapshot of regulator's base thresholds (unprimed)
        self._base_band_low = regulator.energy_band[0]
        self._base_band_high = regulator.energy_band[1]
        self._base_critical_energy = regulator.critical_energy

        # install bias-aware sensing (non-representational: bias
        # lives in the agent's own response function)
        self._install_biased_sensing()

        # per-step record
        self.last_turn_index = None
        self.history = [self._snapshot()]

    # --------------------------------------------------------
    # Public interface — same contract as Bricks 1 & 2
    # --------------------------------------------------------
    def step(self, field: NutrientField, dt: float = 1.0) -> float:
        sensed_before = field.sample(self.agent.x, self.agent.y)
        sensed_after = self.regulator.step(field, dt)
        self._update_directional_bias(sensed_after - sensed_before)
        self._update_stress_priming()
        self.history.append(self._snapshot())
        return sensed_after

    # pass-through properties
    @property
    def x(self): return self.agent.x
    @property
    def y(self): return self.agent.y
    @property
    def heading(self): return self.agent.heading
    @property
    def trace(self): return self.agent.trace
    @property
    def energy(self): return self.regulator.energy
    @property
    def integrity(self): return self.regulator.integrity
    @property
    def dead(self): return self.regulator.dead

    # --------------------------------------------------------
    # Bias-aware sensing
    # --------------------------------------------------------
    def _install_biased_sensing(self):
        """Replace agent.sense_gradient with a bias-amplified version.

        A positive bias makes a sensor angle more attractive (higher
        effective signal). A negative bias suppresses it. The bias is
        *relative to the agent's heading*, so it embodies history-of-
        action rather than a stored world-map.
        """
        agent = self.agent
        angles = self.sensor_angles
        distance = agent.sensor_distance
        biases = self.directional_bias
        owner = self

        def biased_sense(field):
            current = field.sample(
                agent.x + distance * np.cos(agent.heading),
                agent.y + distance * np.sin(agent.heading))
            best_value, best_angle, best_index = current, 0.0, None
            for k, da in enumerate(angles):
                if da == 0.0:
                    continue
                a = agent.heading + da
                v = field.sample(
                    agent.x + distance * np.cos(a),
                    agent.y + distance * np.sin(a))
                weighted = v * (1.0 + biases[k])
                if weighted > best_value:
                    best_value, best_angle, best_index = weighted, da, k
            owner.last_turn_index = best_index
            return best_angle

        agent.sense_gradient = biased_sense

    # --------------------------------------------------------
    # Memory updates
    # --------------------------------------------------------
    def _update_directional_bias(self, sensed_delta):
        """Reinforce the angle slot that produced the sensed change."""
        k = self.last_turn_index
        if k is not None:
            if sensed_delta > self.delta_threshold:
                self.directional_bias[k] += self.bias_gain
            elif sensed_delta < -self.delta_threshold:
                self.directional_bias[k] -= self.bias_gain
            self.directional_bias[k] = np.clip(
                self.directional_bias[k], -self.bias_max, self.bias_max)
        # slow forgetting of all slots
        self.directional_bias[:] *= self.bias_decay

    def _update_stress_priming(self):
        low = self.regulator.energy < self._effective_critical_energy()
        if low and not self._in_stress:
            self.stress_priming = min(
                1.0, self.stress_priming + self.priming_gain)
        self._in_stress = low
        self.stress_priming *= self.priming_decay

        # apply priming to the regulator's thresholds
        self.regulator.energy_band = (
            self._base_band_low + self.priming_band_shift * self.stress_priming,
            self._base_band_high,
        )
        self.regulator.critical_energy = (
            self._base_critical_energy
            + self.priming_critical_shift * self.stress_priming
        )

    def _effective_critical_energy(self):
        return (self._base_critical_energy
                + self.priming_critical_shift * self.stress_priming)

    def _snapshot(self):
        return {
            "x": self.agent.x,
            "y": self.agent.y,
            "energy": self.regulator.energy,
            "integrity": self.regulator.integrity,
            "speed": self.agent.speed,
            "bias": float(self.directional_bias.max()
                          - self.directional_bias.min()),
            "priming": self.stress_priming,
        }


# ============================================================
# Visualization
# ============================================================

def visualize_run(field, mem, title="Structural-Memory Foraging"):
    fig = plt.figure(figsize=(10, 11))
    gs = GridSpec(3, 1, height_ratios=[3, 1.0, 0.8], hspace=0.3)

    # field + trace colored by energy
    ax = fig.add_subplot(gs[0])
    im = ax.imshow(field.grid.T, origin="lower",
                   extent=[0, field.width, 0, field.height], cmap="YlGn")
    plt.colorbar(im, ax=ax, label="Nutrient")
    h = mem.history
    xs = np.array([p["x"] for p in h])
    ys = np.array([p["y"] for p in h])
    es = np.array([p["energy"] for p in h])
    sc = ax.scatter(xs, ys, c=es, cmap="RdYlGn", vmin=0, vmax=1, s=8, zorder=3)
    plt.colorbar(sc, ax=ax, label="Energy", shrink=0.7)
    ax.plot(xs[0], ys[0], "go", ms=10)
    ax.plot(xs[-1], ys[-1], "ko", ms=10)
    ax.set_title(title); ax.set_xlabel("x"); ax.set_ylabel("y")

    # essentials
    ax2 = fig.add_subplot(gs[1])
    steps = np.arange(len(h))
    ax2.plot(steps, es, color="seagreen", label="energy")
    ax2.plot(steps, [p["integrity"] for p in h], color="steelblue",
             label="integrity")
    ax2.axhspan(*mem.regulator.energy_band, color="seagreen", alpha=0.08)
    ax2.axhspan(*mem.regulator.integrity_band, color="steelblue", alpha=0.08)
    ax2.set_ylim(-0.02, 1.05)
    ax2.set_ylabel("essential"); ax2.legend(loc="lower right", fontsize=8)

    # directional bias + priming
    ax3 = fig.add_subplot(gs[2])
    angles_deg = np.degrees(mem.sensor_angles)
    ax3.bar(angles_deg, mem.directional_bias, width=30,
            color="darkorange", alpha=0.8)
    ax3.axhline(0, color="k", lw=0.5)
    ax3.set_xlabel("sensor angle (deg, relative to heading)")
    ax3.set_ylabel("bias")
    ax3.set_ylim(-1.1, 1.1)
    ax3b = ax3.twinx()
    ax3b.plot([0], [mem.stress_priming], "o", color="purple", ms=12,
              label=f"priming = {mem.stress_priming:.2f}")
    ax3b.set_ylim(0, 1); ax3b.set_ylabel("stress priming", color="purple")
    ax3b.legend(loc="upper right", fontsize=8)

    plt.tight_layout(); plt.show()


# ============================================================
# Validation Tests
# ============================================================

def _build(field, energy=0.9, integrity=1.0, consumption_rate=0.0, **kw):
    agent = HyphalAgent(field.width / 2, field.height / 2,
                        heading=0.0, speed=0.5, noise=0.02,
                        consumption_rate=consumption_rate)
    reg = ViabilityRegulator(agent, initial_energy=energy,
                             initial_integrity=integrity)
    return StructuralMemory(reg, **kw)


def test_no_bias_in_uniform_field():
    """Uniform field: no gradient, no bias growth."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=1.0)
    mem = _build(field)
    for _ in range(100):
        mem.step(field)
    assert np.all(np.abs(mem.directional_bias) < 0.05), \
        f"bias grew without a gradient: {mem.directional_bias}"
    print(f"  PASS no bias in uniform   max|b|={np.abs(mem.directional_bias).max():.4f}")


def test_bias_grows_toward_source():
    """Directed gradient: bias concentrates on the side of the source."""
    np.random.seed(1)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(50, 80, amplitude=20.0, sigma=20.0)  # source north
    agent = HyphalAgent(50, 20, heading=0.0, speed=0.5, noise=0.01,
                        consumption_rate=0.0)
    reg = ViabilityRegulator(agent, initial_energy=0.9)
    mem = StructuralMemory(reg, bias_gain=0.05, bias_decay=0.999)
    for _ in range(80):
        mem.step(field)
    # +pi/2 slot should be the dominant bias (index 4)
    assert mem.directional_bias[4] > 0.2, \
        f"bias at +pi/2 too small: {mem.directional_bias}"
    # and it should dominate the opposite slot
    assert mem.directional_bias[4] > mem.directional_bias[0] + 0.2, \
        f"asymmetric bias expected: {mem.directional_bias}"
    print(f"  PASS directional bias     b(+pi/2)={mem.directional_bias[4]:.3f} "
          f"b(-pi/2)={mem.directional_bias[0]:.3f}")


def test_bias_decays_without_signal():
    """Barren field: biases should slowly forget."""
    np.random.seed(2)
    field = NutrientField(100, 100, initial=0.0)
    mem = _build(field, bias_decay=0.98)
    mem.directional_bias[4] = 1.0
    for _ in range(200):
        mem.step(field)
    assert abs(mem.directional_bias[4]) < 0.05, \
        f"bias did not decay: {mem.directional_bias[4]:.3f}"
    print(f"  PASS bias decay           b(+pi/2) 1.000 -> "
          f"{mem.directional_bias[4]:.3f}")


def test_directional_regrowth():
    """Trained agent outperforms a fresh agent in a noisy gradient."""
    def run(field_seed, trained_state):
        rng = np.random.RandomState(field_seed)
        field = NutrientField(100, 100, initial=0.0)
        field.add_gaussian(50, 80, amplitude=20.0, sigma=25.0)
        # add noise to the field, so biased sensing matters
        field.grid += rng.normal(0, 1.0, field.grid.shape)
        field.grid = np.clip(field.grid, 0.0, None)
        agent = HyphalAgent(50, 20, heading=0.0, speed=0.5, noise=0.05,
                            consumption_rate=0.0)
        reg = ViabilityRegulator(agent, initial_energy=0.9)
        mem = StructuralMemory(reg, bias_gain=0.05, bias_decay=0.999)
        if trained_state is not None:
            mem.directional_bias[:] = trained_state
        for _ in range(60):
            mem.step(field)
        return mem.y

    # train on a clean field
    np.random.seed(3)
    clean = NutrientField(100, 100, initial=0.0)
    clean.add_gaussian(50, 80, amplitude=20.0, sigma=25.0)
    trainer = _build(clean, bias_gain=0.05, bias_decay=0.999)
    for _ in range(120):
        trainer.step(clean)
    trained_bias = trainer.directional_bias.copy()

    # average over multiple noisy fields to reduce variance
    fresh_y = np.mean([run(s, None) for s in range(5)])
    trained_y = np.mean([run(s, trained_bias) for s in range(5)])
    assert trained_y > fresh_y + 1.0, \
        f"trained {trained_y:.1f} vs fresh {fresh_y:.1f}"
    print(f"  PASS directional regrowth  trained y={trained_y:.1f} "
          f"vs fresh y={fresh_y:.1f}")


def test_priming_accumulates():
    """Entering stress must raise the priming scalar."""
    np.random.seed(4)
    field = NutrientField(100, 100, initial=0.0)
    mem = _build(field, energy=0.5, priming_decay=1.0)
    p0 = mem.stress_priming
    for _ in range(200):
        mem.step(field)
        if mem.stress_priming > p0:
            break
    assert mem.stress_priming > p0, "priming never increased"
    print(f"  PASS priming accumulates  {p0:.2f} -> {mem.stress_priming:.2f}")


def test_priming_shifts_slowdown():
    """High priming -> agent conserves (slows) at a higher energy."""
    def slowdown_energy(priming):
        np.random.seed(5)
        field = NutrientField(100, 100, initial=0.0)
        mem = _build(field, energy=1.0, priming_decay=1.0)
        mem.stress_priming = priming
        base_speed = mem.regulator._base["speed"]
        for _ in range(300):
            mem.step(field)
            if mem.agent.speed < base_speed - 1e-9:
                return mem.energy
        return 0.0

    e_fresh = slowdown_energy(0.0)
    e_primed = slowdown_energy(1.0)
    assert e_primed > e_fresh + 0.05, \
        f"primed {e_primed:.2f} not earlier than fresh {e_fresh:.2f}"
    print(f"  PASS priming anticipation fresh slows at E={e_fresh:.2f}, "
          f"primed at E={e_primed:.2f}")


def test_chemotaxis_intact():
    """Full stack (1+2+3) still climbs a clean gradient."""
    np.random.seed(6)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    agent = HyphalAgent(20, 50, heading=0.0, noise=0.02, speed=0.5,
                        consumption_rate=0.0)
    reg = ViabilityRegulator(agent, initial_energy=0.9)
    mem = StructuralMemory(reg)
    for _ in range(200):
        mem.step(field)
    assert mem.x > 40, f"failed to climb: x={mem.x:.1f}"
    print(f"  PASS chemotaxis intact    final=({mem.x:.1f}, {mem.y:.1f})")


def run_all_tests():
    print("=" * 64)
    print(" Brick 3 — Structural Memory Validation")
    print("=" * 64)
    test_no_bias_in_uniform_field()
    test_bias_grows_toward_source()
    test_bias_decays_without_signal()
    test_directional_regrowth()
    test_priming_accumulates()
    test_priming_shifts_slowdown()
    test_chemotaxis_intact()
    print("=" * 64)
    print(" All tests passed.")
    print("=" * 64)


# ============================================================
# Demo
# ============================================================

def demo():
    """Train, then re-encounter a similar landscape: the agent
    should show persistent directional bias and primed stress
    response, and route toward the source more decisively."""
    np.random.seed(42)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(65, 70, amplitude=20.0, sigma=15.0)
    field.add_gaussian(30, 40, amplitude=3.0, sigma=6.0)  # small oasis
    field.grid += np.random.RandomState(0).normal(0, 0.8, field.grid.shape)
    field.grid = np.clip(field.grid, 0.0, None)

    agent = HyphalAgent(15, 15, heading=0.4, speed=0.5, noise=0.1,
                        consumption_rate=0.02)
    reg = ViabilityRegulator(agent, initial_energy=0.7, initial_integrity=0.85)
    mem = StructuralMemory(reg)

    for _ in range(350):
        mem.step(field)
        if mem.dead:
            break

    title = (f"Brick 3 — structural memory  "
             f"(E={mem.energy:.2f}, I={mem.integrity:.2f}, "
             f"priming={mem.stress_priming:.2f})")
    visualize_run(field, mem, title=title)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
