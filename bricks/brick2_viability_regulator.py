"""
brick2_viability_regulator.py
=============================
Brick 2 of the artificial mycelial network architecture.

Wraps a HyphalAgent (Brick 1) with two essential variables —
energy and integrity — each governed by a viability band.
When a variable drifts out of band, the regulator modulates the
agent's *existing* behavior (speed, hence movement cost and
structural strain). It adds no new actuators and performs no
global resets: only local, feedback-guided corrective behavior,
following Ashby's essential variables and Šekrst (2026) on
internal viability maintenance.

Dependency: brick1_hyphal_agent.py (same directory).
Composition: ViabilityRegulator wraps HyphalAgent. Later bricks
wrap the regulator in turn, forming a chain.

Interface hooks for future bricks:
  [BRICK 3] history of (x, y, energy, integrity) enables trace memory
  [BRICK 4] self.surplus flag (energy above band) marks branch points
  [BRICK 6] agent.speed modulation generalizes to turn-rate modulation
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from brick1_hyphal_agent import NutrientField, HyphalAgent


# ============================================================
# Brick 2: Viability Regulator
# ============================================================

class ViabilityRegulator:
    """Essential-variable controller wrapping a HyphalAgent.

    Essential variables:
      energy    in [0, 1]  viability band (0.2, 0.9)
      integrity in [0, 1]  viability band (0.3, 1.0)

    Dynamics per step (dt = 1.0):
      energy  += intake_rate * sensed
               - metabolism_rate
               - movement_cost * |speed|
               - repair_energy_cost   (only while repairing)

      integrity += repair_rate         (only while repairing)
                 - strain_rate * |speed|
                 - stress_damage       (only while energy < stress_threshold)

    Corrective behavior (local modulation of agent.speed):
      energy   < band_low       -> speed *= low_energy_factor
      energy   < critical       -> speed  = 0   (immobile, can still absorb)
      integrity< band_low       -> speed *= low_integrity_factor
      integrity< critical       -> speed  = 0

    Death: integrity <= 0. step() becomes a no-op.
    """

    def __init__(
        self,
        agent: HyphalAgent,
        initial_energy: float = 1.0,
        initial_integrity: float = 1.0,
        # viability bands
        energy_band: tuple = (0.2, 0.9),
        integrity_band: tuple = (0.3, 1.0),
        critical_energy: float = 0.1,
        critical_integrity: float = 0.1,
        # metabolic rates
        metabolism_rate: float = 0.005,
        intake_rate: float = 0.1,
        movement_cost: float = 0.02,
        strain_rate: float = 0.01,
        stress_energy_threshold: float = 0.2,
        stress_damage: float = 0.002,
        # repair
        repair_rate: float = 0.01,
        repair_energy_cost: float = 0.01,
        repair_target: float = 0.7,
        repair_min_energy: float = 0.3,
        # modulation factors
        low_energy_speed_factor: float = 0.5,
        low_integrity_speed_factor: float = 0.6,
    ):
        self.agent = agent
        self._base = {
            "speed": agent.speed,
            "turn_rate": agent.turn_rate,
            "noise": agent.noise,
        }

        self.energy_band = energy_band
        self.integrity_band = integrity_band
        self.critical_energy = critical_energy
        self.critical_integrity = critical_integrity

        self.metabolism_rate = metabolism_rate
        self.intake_rate = intake_rate
        self.movement_cost = movement_cost
        self.strain_rate = strain_rate
        self.stress_energy_threshold = stress_energy_threshold
        self.stress_damage = stress_damage

        self.repair_rate = repair_rate
        self.repair_energy_cost = repair_energy_cost
        self.repair_target = repair_target
        self.repair_min_energy = repair_min_energy

        self.low_energy_speed_factor = low_energy_speed_factor
        self.low_integrity_speed_factor = low_integrity_speed_factor

        # essential variables
        self.energy = float(initial_energy)
        self.integrity = float(initial_integrity)
        self._repairing = False
        self.dead = False
        self.surplus = False             # [BRICK 4] branch trigger

        # history for visualization and [BRICK 3] memory traces
        self.history = [self._snapshot()]

    # --------------------------------------------------------
    # Public interface — matches Brick 1's step signature
    # --------------------------------------------------------
    def step(self, field: NutrientField, dt: float = 1.0) -> float:
        """One regulated step: modulate → move → update essentials."""
        if self.dead:
            return 0.0
        self._modulate_behavior()
        actual_speed = self.agent.speed
        sensed = self.agent.step(field, dt)
        self._update_essentials(sensed, actual_speed, dt)
        self.history.append(self._snapshot())
        if self.integrity <= 0.0:
            self.dead = True
        return sensed

    # Pass-throughs so visualizations / tests can treat this like an agent
    @property
    def x(self):
        return self.agent.x

    @property
    def y(self):
        return self.agent.y

    @property
    def heading(self):
        return self.agent.heading

    @property
    def trace(self):
        return self.agent.trace

    # --------------------------------------------------------
    # Internals
    # --------------------------------------------------------
    def _modulate_behavior(self):
        """Restore base params, then apply band-based modulation."""
        for k, v in self._base.items():
            setattr(self.agent, k, v)

        # energy cascade
        if self.energy < self.energy_band[0]:
            self.agent.speed *= self.low_energy_speed_factor
        if self.energy < self.critical_energy:
            self.agent.speed = 0.0

        # integrity cascade (compounds with energy)
        if self.integrity < self.integrity_band[0]:
            self.agent.speed *= self.low_integrity_speed_factor
        if self.integrity < self.critical_integrity:
            self.agent.speed = 0.0

    def _update_essentials(self, sensed, actual_speed, dt):
        # repair active only when damaged but not starved
        self._repairing = (
            self.integrity < self.repair_target
            and self.energy > self.repair_min_energy
        )

        intake = self.intake_rate * sensed * dt
        metabolism = self.metabolism_rate * dt
        movement = self.movement_cost * abs(actual_speed) * dt
        repair_cost = self.repair_energy_cost * dt if self._repairing else 0.0

        self.energy += intake - metabolism - movement - repair_cost
        self.energy = float(np.clip(self.energy, 0.0, 1.0))
        self.surplus = self.energy > self.energy_band[1]

        strain = self.strain_rate * abs(actual_speed) * dt
        stress = (
            self.stress_damage * dt
            if self.energy < self.stress_energy_threshold
            else 0.0
        )
        repair = self.repair_rate * dt if self._repairing else 0.0

        self.integrity += repair - strain - stress
        self.integrity = float(np.clip(self.integrity, 0.0, 1.0))

    def _snapshot(self):
        return {
            "x": self.agent.x,
            "y": self.agent.y,
            "energy": self.energy,
            "integrity": self.integrity,
            "speed": self.agent.speed,
        }


# ============================================================
# Visualization
# ============================================================

def visualize_run(field, regulator, title="Viability-Regulated Foraging"):
    fig = plt.figure(figsize=(9, 10))
    gs = GridSpec(2, 1, height_ratios=[3, 1.3], hspace=0.25)

    # --- top: field + energy-colored trace ---
    ax = fig.add_subplot(gs[0])
    im = ax.imshow(field.grid.T, origin="lower",
                   extent=[0, field.width, 0, field.height], cmap="YlGn")
    plt.colorbar(im, ax=ax, label="Nutrient")

    h = regulator.history
    xs = np.array([p["x"] for p in h])
    ys = np.array([p["y"] for p in h])
    es = np.array([p["energy"] for p in h])
    sc = ax.scatter(xs, ys, c=es, cmap="RdYlGn", vmin=0, vmax=1,
                    s=8, zorder=3)
    plt.colorbar(sc, ax=ax, label="Energy", shrink=0.7)
    ax.plot(xs[0], ys[0], "go", ms=10, label="Start")
    ax.plot(xs[-1], ys[-1], "ko", ms=10, label="End")
    ax.set_title(title)
    ax.set_xlabel("x"); ax.set_ylabel("y")
    ax.legend(loc="upper left")

    # --- bottom: essential variables over time ---
    ax2 = fig.add_subplot(gs[1])
    steps = np.arange(len(h))
    ax2.plot(steps, es, color="seagreen", label="energy")
    ax2.plot(steps, [p["integrity"] for p in h], color="steelblue",
             label="integrity")
    ax2.axhspan(*regulator.energy_band, color="seagreen", alpha=0.08,
                label="energy band")
    ax2.axhspan(*regulator.integrity_band, color="steelblue", alpha=0.08,
                label="integrity band")
    ax2.axhline(regulator.critical_energy, color="seagreen", ls=":",
                lw=0.8)
    ax2.axhline(regulator.critical_integrity, color="steelblue", ls=":",
                lw=0.8)
    ax2.set_ylim(-0.02, 1.05)
    ax2.set_xlabel("step")
    ax2.set_ylabel("value")
    ax2.legend(loc="lower right", fontsize=8, ncol=2)
    ax2.set_title("Essential variables")

    plt.tight_layout()
    plt.show()


# ============================================================
# Validation Tests
# ============================================================

def _fresh(field, energy=1.0, integrity=1.0, **kw):
    agent = HyphalAgent(field.width / 2, field.height / 2,
                        heading=0.0, speed=0.5, noise=0.02)
    return ViabilityRegulator(agent, initial_energy=energy,
                              initial_integrity=integrity, **kw)


def test_modulation_inactive_when_healthy():
    """With all essentials in band, speed must equal base speed."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=1.0)
    reg = _fresh(field, energy=0.8, integrity=1.0)
    base_speed = reg._base["speed"]
    for _ in range(20):
        reg.step(field)
        assert abs(reg.agent.speed - base_speed) < 1e-9, \
            f"unexpected modulation: {reg.agent.speed}"
    print("  PASS no modulation when healthy")


def test_energy_depletion_barren():
    """In a barren field, energy falls; agent slows then stops."""
    np.random.seed(1)
    field = NutrientField(100, 100, initial=0.0)
    reg = _fresh(field, energy=0.5, integrity=1.0)
    speeds = []
    for _ in range(120):
        reg.step(field)
        speeds.append(reg.agent.speed)
    assert reg.energy <= 0.01, f"energy did not deplete: {reg.energy:.3f}"
    assert any(s < reg._base["speed"] for s in speeds), "never slowed"
    assert speeds[-1] == 0.0, f"did not stop: {speeds[-1]}"
    print(f"  PASS energy depletion     E={reg.energy:.3f}  "
          f"I={reg.integrity:.3f}  final speed=0")


def test_energy_recovery_rich():
    """Start starved in a rich field; energy must climb back into band."""
    np.random.seed(2)
    field = NutrientField(100, 100, initial=1.0)
    reg = _fresh(field, energy=0.1, integrity=1.0)
    for _ in range(40):
        reg.step(field)
    assert reg.energy > 0.5, f"did not recover: {reg.energy:.3f}"
    print(f"  PASS energy recovery      E={reg.energy:.3f}")


def test_integrity_repair():
    """Start damaged but fed; integrity must climb."""
    np.random.seed(3)
    field = NutrientField(100, 100, initial=1.0)
    reg = _fresh(field, energy=0.8, integrity=0.2)
    for _ in range(60):
        reg.step(field)
    assert reg.integrity > 0.35, f"did not repair: {reg.integrity:.3f}"
    print(f"  PASS integrity repair     I={reg.integrity:.3f}")


def test_stress_damage():
    """Starved agent loses integrity via stress, even without movement."""
    np.random.seed(4)
    field = NutrientField(100, 100, initial=0.0)
    reg = _fresh(field, energy=0.15, integrity=1.0)   # below stress threshold
    i0 = reg.integrity
    for _ in range(30):
        reg.step(field)
    # some loss is from strain too, but stress adds a floor
    assert reg.integrity < i0 - 0.05, \
        f"stress damage too small: {i0:.3f} -> {reg.integrity:.3f}"
    print(f"  PASS stress damage        I {i0:.3f} -> {reg.integrity:.3f}")


def test_chemotaxis_still_works():
    """A healthy regulated agent still climbs a gradient like Brick 1."""
    np.random.seed(5)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    agent = HyphalAgent(20, 50, heading=0.0, noise=0.02, speed=0.5)
    reg = ViabilityRegulator(agent, initial_energy=0.9,
                             initial_integrity=1.0)
    for _ in range(200):
        reg.step(field)
    assert reg.x > 40, f"failed to climb: x={reg.x:.1f}"
    print(f"  PASS chemotaxis intact    final=({reg.x:.1f}, {reg.y:.1f})")


def test_death():
    """Integrity at zero -> dead; step() becomes a no-op."""
    np.random.seed(6)
    field = NutrientField(100, 100, initial=1.0)
    reg = _fresh(field, energy=0.5, integrity=0.0)
    reg.dead = True
    x0, y0 = reg.x, reg.y
    for _ in range(10):
        assert reg.step(field) == 0.0
    assert reg.x == x0 and reg.y == y0
    print("  PASS death                no activity once dead")


def run_all_tests():
    print("=" * 60)
    print(" Brick 2 — Viability Regulator Validation")
    print("=" * 60)
    test_modulation_inactive_when_healthy()
    test_energy_depletion_barren()
    test_energy_recovery_rich()
    test_integrity_repair()
    test_stress_damage()
    test_chemotaxis_still_works()
    test_death()
    print("=" * 60)
    print(" All tests passed.")
    print("=" * 60)


# ============================================================
# Demo
# ============================================================

def demo():
    """Agent starts low on energy in a poor corner, forages toward
    a nutrient patch, recovers, and repairs along the way."""
    np.random.seed(42)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(60, 60, amplitude=10.0, sigma=12.0)
    field.add_gaussian(25, 75, amplitude=4.0, sigma=6.0)   # small oasis

    agent = HyphalAgent(10, 10, heading=0.6, speed=0.5, noise=0.15)
    reg = ViabilityRegulator(agent,
                             initial_energy=0.22,
                             initial_integrity=0.55)
    for _ in range(400):
        reg.step(field)
        if reg.dead:
            break
    visualize_run(field, reg,
                  title="Brick 2 — regulated foraging "
                        f"(final E={reg.energy:.2f}, I={reg.integrity:.2f})")


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
