"""
brick1_hyphal_agent.py
======================
Brick 1 of the artificial mycelial network architecture.

A minimal autonomous agent inspired by fungal hyphal tips
(Šekrst 2026, "Fungal Memory and Minimal Cognition").

Design principles:
  - No central controller, no global map
  - Local sensing only (nutrient field sampled at a few offsets)
  - Chemotaxis via discrete gradient estimation
  - Resource consumption depletes the local field
  - Self-contained and testable in isolation

Interface hooks for future bricks are marked with [BRICK N].
"""

import numpy as np
import matplotlib.pyplot as plt


# ============================================================
# Environment: Nutrient Field
# ============================================================

class NutrientField:
    """A 2D scalar field of nutrient concentration.

    Stored on a regular grid; supports bilinear sampling and
    consumption at continuous coordinates. The agent only ever
    interacts with this through `sample()` and `consume()`.
    """

    def __init__(self, width, height, resolution=1.0, initial=0.0):
        self.width = width
        self.height = height
        self.resolution = resolution
        self.nx = int(width / resolution) + 1
        self.ny = int(height / resolution) + 1
        self.grid = np.full((self.nx, self.ny), initial, dtype=float)

    def sample(self, x, y):
        """Bilinear interpolation of nutrient at continuous (x, y)."""
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        i0, j0 = int(np.floor(gx)), int(np.floor(gy))
        i1, j1 = min(i0 + 1, self.nx - 1), min(j0 + 1, self.ny - 1)
        fx, fy = gx - i0, gy - j0
        return (self.grid[i0, j0] * (1 - fx) * (1 - fy) +
                self.grid[i1, j0] * fx * (1 - fy) +
                self.grid[i0, j1] * (1 - fx) * fy +
                self.grid[i1, j1] * fx * fy)

    def consume(self, x, y, amount):
        """Remove `amount` distributed by bilinear weights."""
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        i0, j0 = int(np.floor(gx)), int(np.floor(gy))
        i1, j1 = min(i0 + 1, self.nx - 1), min(j0 + 1, self.ny - 1)
        fx, fy = gx - i0, gy - j0
        self.grid[i0, j0] = max(0, self.grid[i0, j0] - amount * (1 - fx) * (1 - fy))
        self.grid[i1, j0] = max(0, self.grid[i1, j0] - amount * fx * (1 - fy))
        self.grid[i0, j1] = max(0, self.grid[i0, j1] - amount * (1 - fx) * fy)
        self.grid[i1, j1] = max(0, self.grid[i1, j1] - amount * fx * fy)

    def add_gaussian(self, cx, cy, amplitude, sigma):
        """Add a Gaussian nutrient source centered at (cx, cy)."""
        xs = np.arange(self.nx) * self.resolution
        ys = np.arange(self.ny) * self.resolution
        X, Y = np.meshgrid(xs, ys, indexing='ij')
        self.grid += amplitude * np.exp(-((X - cx)**2 + (Y - cy)**2) / (2 * sigma**2))

    def total_nutrient(self):
        return self.grid.sum() * self.resolution**2


# ============================================================
# Agent: Hyphal Tip
# ============================================================

class HyphalAgent:
    """A minimal autonomous hyphal tip.

    Senses nutrient at several forward offsets, turns toward the
    best direction (bounded turn rate), moves, and consumes.
    """

    def __init__(self, x, y, heading=0.0, speed=0.5,
                 sensor_distance=2.0, sensor_angles=None,
                 turn_rate=0.3, noise=0.1, consumption_rate=0.01):
        self.x = x
        self.y = y
        self.heading = heading            # radians, 0 = +x
        self.speed = speed
        self.sensor_distance = sensor_distance
        self.sensor_angles = (np.array([-np.pi/2, -np.pi/4, 0.0, np.pi/4, np.pi/2])
                              if sensor_angles is None else np.asarray(sensor_angles))
        self.turn_rate = turn_rate
        self.noise = noise
        self.consumption_rate = consumption_rate

        # [BRICK 2] will add: self.energy, self.integrity, viability bounds
        # [BRICK 3] will add: self.persistence_bias, self.branch_bias (trace memory)
        # [BRICK 6] will add: self.direction_momentum (Spitzenkörper emulator)

        self.trace = [(x, y)]

    def sense_gradient(self, field):
        """Return the relative angle that most increases sensed nutrient.

        Ties favor the current heading (avoids circular drift in
        uniform fields). This is the only 'decision' the agent makes.
        """
        current = field.sample(
            self.x + self.sensor_distance * np.cos(self.heading),
            self.y + self.sensor_distance * np.sin(self.heading))
        best_value, best_angle = current, 0.0
        for da in self.sensor_angles:
            if da == 0.0:
                continue
            a = self.heading + da
            v = field.sample(self.x + self.sensor_distance * np.cos(a),
                             self.y + self.sensor_distance * np.sin(a))
            if v > best_value:
                best_value, best_angle = v, da
        return best_angle

    def step(self, field, dt=1.0):
        """One step: sense → turn → move → consume. Returns sensed value."""
        da = self.sense_gradient(field)
        self.heading += np.clip(da, -self.turn_rate, self.turn_rate)
        self.heading += np.random.normal(0, self.noise)        # exploration jitter
        self.x += self.speed * dt * np.cos(self.heading)
        self.y += self.speed * dt * np.sin(self.heading)
        field.consume(self.x, self.y, self.consumption_rate * dt)
        self.trace.append((self.x, self.y))
        return field.sample(self.x, self.y)   # [BRICK 2] consumes this for viability


# ============================================================
# Visualization
# ============================================================

def visualize_run(field, agent, title="Hyphal Agent Foraging"):
    fig, ax = plt.subplots(figsize=(8, 8))
    extent = [0, field.width, 0, field.height]
    im = ax.imshow(field.grid.T, origin='lower', extent=extent, cmap='YlGn')
    plt.colorbar(im, ax=ax, label='Nutrient')
    t = np.array(agent.trace)
    ax.plot(t[:, 0], t[:, 1], 'b-', lw=1, alpha=0.7, label='Trace')
    ax.plot(t[0, 0], t[0, 1], 'go', ms=9, label='Start')
    ax.plot(t[-1, 0], t[-1, 1], 'ro', ms=9, label='End')
    ax.set_xlabel('x'); ax.set_ylabel('y'); ax.set_title(title)
    ax.legend(); plt.tight_layout(); plt.show()


# ============================================================
# Validation Tests
# ============================================================

def test_uniform_field():
    """In a uniform field the agent should move roughly straight."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=1.0)
    agent = HyphalAgent(50, 50, heading=0.0, noise=0.05)
    for _ in range(100):
        agent.step(field)
    dx, dy = agent.x - 50, agent.y - 50
    assert dx > 20 and abs(dy) < 10, f"dx={dx:.1f}, dy={dy:.1f}"
    print(f"  PASS uniform field        dx={dx:.1f}, dy={dy:.1f}")


def test_chemotaxis():
    """In a gradient the agent should climb toward the source."""
    np.random.seed(1)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    agent = HyphalAgent(20, 50, heading=0.0, noise=0.02, speed=0.5)
    for _ in range(200):
        agent.step(field)
    assert agent.x > 40, f"Agent failed to climb: x={agent.x:.1f}"
    print(f"  PASS chemotaxis           final=({agent.x:.1f}, {agent.y:.1f})")


def test_consumption():
    """Agent should deplete nutrient along its path."""
    np.random.seed(2)
    field = NutrientField(100, 100, initial=1.0)
    initial = field.total_nutrient()
    agent = HyphalAgent(50, 50, consumption_rate=0.1)
    for _ in range(100):
        agent.step(field)
    final = field.total_nutrient()
    assert final < initial, "No depletion observed"
    print(f"  PASS consumption          {initial:.1f} -> {final:.1f}")


def test_continuity():
    """No teleportation: consecutive positions stay within one step."""
    np.random.seed(3)
    field = NutrientField(100, 100, initial=1.0)
    agent = HyphalAgent(50, 50, speed=0.5)
    prev = (agent.x, agent.y)
    for _ in range(50):
        agent.step(field)
        d = np.hypot(agent.x - prev[0], agent.y - prev[1])
        assert d < 1.0, f"Jumped {d:.2f} in one step"
        prev = (agent.x, agent.y)
    print("  PASS continuity           no teleportation")


def run_all_tests():
    print("=" * 56)
    print(" Brick 1 — Hyphal Agent Validation")
    print("=" * 56)
    test_uniform_field()
    test_chemotaxis()
    test_consumption()
    test_continuity()
    print("=" * 56)
    print(" All tests passed.")
    print("=" * 56)


# ============================================================
# Demo
# ============================================================

def demo():
    np.random.seed(7)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(70, 40, amplitude=10.0, sigma=10.0)
    field.add_gaussian(30, 70, amplitude=8.0, sigma=8.0)
    agent = HyphalAgent(10, 10, heading=0.5, speed=0.5, noise=0.1)
    for _ in range(300):
        agent.step(field)
    visualize_run(field, agent, "Brick 1 — Hyphal Agent Foraging")


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
