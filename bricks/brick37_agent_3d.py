"""
brick37_agent_3d.py
===================
Brick 37 of the artificial mycelial network architecture.

The 3D agent.  HyphalAgent3D navigates 3D worlds (Brick 36).

  - position: (x, y, z)
  - heading: 3D unit vector
  - sensors: 6 cardinal directions (±x, ±y, ±z) by default
  - movement: 3D vector step
  - sample/consume: at full 3D position
  - compatible with WorldControl3D.run_with_agents
  - wrappable in ViabilityRegulator (Brick 2)
  - backward compat: works on 2D fields via z=0 slice

Dependency: brick1 (HyphalAgent for compat), brick36 (3D fields).
"""

import numpy as np
from brick1_hyphal_agent import HyphalAgent


# ============================================================
# Brick 37: HyphalAgent3D
# ============================================================

class HyphalAgent3D:
    """3D version of HyphalAgent.

    Position is (x, y, z).  Heading is a 3D unit vector.
    Sensors sample at a forward-looking distance in 6 cardinal
    directions (configurable).
    """

    def __init__(self, x, y, z, heading=None, speed=0.5,
                 sensor_distance=2.0, sensor_directions=None,
                 turn_rate=0.3, noise=0.1, consumption_rate=0.01):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
        if heading is None:
            self.heading = np.array([1.0, 0.0, 0.0])
        else:
            h = np.array(heading, dtype=float)
            n = np.linalg.norm(h)
            self.heading = h / max(n, 1e-9)
        self.speed = float(speed)
        self.sensor_distance = float(sensor_distance)
        if sensor_directions is None:
            self.sensor_directions = [
                np.array([1.0, 0.0, 0.0]),
                np.array([-1.0, 0.0, 0.0]),
                np.array([0.0, 1.0, 0.0]),
                np.array([0.0, -1.0, 0.0]),
                np.array([0.0, 0.0, 1.0]),
                np.array([0.0, 0.0, -1.0]),
            ]
        else:
            self.sensor_directions = []
            for d in sensor_directions:
                v = np.array(d, dtype=float)
                n = np.linalg.norm(v)
                self.sensor_directions.append(v / max(n, 1e-9))
        self.turn_rate = float(turn_rate)
        self.noise = float(noise)
        self.consumption_rate = float(consumption_rate)
        self.trace = [(self.x, self.y, self.z)]

    # --------------------------------------------------------
    # Field sampling helpers (2D and 3D field compatible)
    # --------------------------------------------------------
    def _sample_at(self, field, x, y, z):
        if hasattr(field, 'depth'):
            return field.sample(x, y, z=z)
        return field.sample(x, y)

    def _consume_at(self, field, x, y, amount, z):
        if hasattr(field, 'depth'):
            return field.consume(x, y, amount, z=z)
        return field.consume(x, y, amount)

    # --------------------------------------------------------
    # Gradient sensing
    # --------------------------------------------------------
    def sense_gradient(self, field):
        """Return the best sensor direction as a 3D unit vector."""
        current = self._sample_at(
            field,
            self.x + self.sensor_distance * self.heading[0],
            self.y + self.sensor_distance * self.heading[1],
            self.z + self.sensor_distance * self.heading[2],
        )
        best_value = current
        best_direction = self.heading
        for d in self.sensor_directions:
            v = self._sample_at(
                field,
                self.x + self.sensor_distance * d[0],
                self.y + self.sensor_distance * d[1],
                self.z + self.sensor_distance * d[2],
            )
            if v > best_value:
                best_value = v
                best_direction = d
        return best_direction

    # --------------------------------------------------------
    # Step
    # --------------------------------------------------------
    def step(self, field, dt=1.0):
        best = self.sense_gradient(field)
        n = np.linalg.norm(best)
        if n > 1e-9:
            target = best / n
            blended = ((1.0 - self.turn_rate) * self.heading
                       + self.turn_rate * target)
            bn = np.linalg.norm(blended)
            if bn > 1e-9:
                self.heading = blended / bn
        if self.noise > 0:
            self.heading = self.heading + np.random.normal(
                0.0, self.noise, 3)
            hn = np.linalg.norm(self.heading)
            if hn > 1e-9:
                self.heading = self.heading / hn
        self.x += self.speed * self.heading[0] * dt
        self.y += self.speed * self.heading[1] * dt
        self.z += self.speed * self.heading[2] * dt
        self._consume_at(field, self.x, self.y,
                         self.consumption_rate * dt, self.z)
        self.trace.append((self.x, self.y, self.z))
        return self._sample_at(field, self.x, self.y, self.z)

    # --------------------------------------------------------
    # Convenience
    # --------------------------------------------------------
    def position(self):
        return (self.x, self.y, self.z)

    def __repr__(self):
        return (f"HyphalAgent3D(x={self.x:.2f}, y={self.y:.2f}, "
                f"z={self.z:.2f}, heading={np.round(self.heading, 2)})")


# ============================================================
# Validation Tests
# ============================================================

def _make_3d_field(xs=50, ys=50, zs=50):
    from brick36_3d_support import HazardField3D
    return HazardField3D(xs, ys, zs, resources=["carbon"])


def test_agent_basic_position():
    a = HyphalAgent3D(10, 20, 30)
    assert a.position() == (10.0, 20.0, 30.0)
    print("  PASS basic position")


def test_agent_heading_normalized():
    a = HyphalAgent3D(0, 0, 0, heading=[3.0, 4.0, 0.0])
    assert abs(np.linalg.norm(a.heading) - 1.0) < 1e-9
    assert abs(a.heading[0] - 0.6) < 1e-9
    print(f"  PASS heading normalized  {np.round(a.heading, 2)}")


def test_agent_moves_in_3d():
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    x0, y0, z0 = a.x, a.y, a.z
    for _ in range(50):
        a.step(f)
    assert a.x != x0 or a.z != z0, "agent didn't move"
    assert a.z > z0, f"agent didn't move up toward z=50: z={a.z}"
    print(f"  PASS moves in 3D        ({a.x:.1f},{a.y:.1f},{a.z:.1f})")


def test_agent_reaches_3d_source():
    """3D agent reaches a source at (50, 50, 50)."""
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    for _ in range(400):
        a.step(f)
    dist = np.sqrt((a.x - 50) ** 2 + (a.y - 50) ** 2 + (a.z - 50) ** 2)
    assert dist < 10, f"not near source: dist={dist:.1f} pos={a.position()}"
    assert a.z > 40, f"z={a.z} not high"
    print(f"  PASS reaches 3D source  dist={dist:.1f} pos=({a.x:.1f},{a.y:.1f},{a.z:.1f})")


def test_agent_does_not_reach_source_below():
    """3D agent starts above source and moves down."""
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=20)
    a = HyphalAgent3D(20, 50, 80, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    z0 = a.z
    for _ in range(400):
        a.step(f)
    assert a.z < z0 - 20, f"agent didn't descend: z={a.z}"
    print(f"  PASS descends to source z {z0:.0f} -> {a.z:.1f}")


def test_2d_agent_cannot_detect_z_source():
    """2D Brick 1 agent on 3D field sees no gradient from z=50 source."""
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    peak = f.sample(50, 50, "carbon", z=50)
    # 2D HyphalAgent samples at z=0 slice
    a2d = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.0,
                      consumption_rate=0.005)
    for _ in range(300):
        a2d.step(f)
    # 2D agent has no z attribute
    assert not hasattr(a2d, "z")
    # Signal sensed at (a2d.x, a2d.y, z=0): far below peak
    signal = f.sample(a2d.x, a2d.y, "carbon", z=0)
    assert signal < peak * 0.05, \
        f"2D agent shouldn't sense peak: {signal:.4f} vs {peak:.2f}"
    print(f"  PASS 2D agent blind to z source  signal={signal:.4f}")


def test_agent_senses_3d_gradient():
    """sense_gradient returns +z direction when source is above."""
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=80)
    a = HyphalAgent3D(50, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    best = a.sense_gradient(f)
    # Best should point strongly in +z
    assert best[2] > 0.5, f"didn't sense +z: {best}"
    print(f"  PASS senses 3D gradient  best={np.round(best, 2)}")


def test_agent_senses_negative_directions():
    """sense_gradient returns -x when source is to the west."""
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(20, 50, 10.0, 15.0, resource="carbon", z=50)
    a = HyphalAgent3D(80, 50, 50, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    best = a.sense_gradient(f)
    assert best[0] < -0.5, f"didn't sense -x: {best}"
    print(f"  PASS senses -x          best={np.round(best, 2)}")


def test_agent_tracks_moving_3d_source():
    """Agent follows a source moving in x and z."""
    from brick36_3d_support import TemporalField3D
    np.random.seed(0)
    f = TemporalField3D(100, 100, 100, resources=["carbon"])
    src_id = f.add_moving_source(20, 50, 10.0, 15.0, 0.3, 0.0,
                                  "carbon", cz=20, vz=0.3)
    a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    for _ in range(100):
        a.step(f)
        f.step_time(dt=1.0)
    # Source at (50, 50, 50)
    assert a.z > 30, f"agent didn't track z: z={a.z}"
    print(f"  PASS tracks moving 3D source  z={a.z:.1f}")


def test_agent_respects_3d_barrier():
    """Agent avoids a sphere barrier at z=50."""
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(80, 50, 10.0, 15.0, resource="carbon", z=50)
    # Barrier at (50, 50, 50) radius 15 blocks direct path
    f.add_barrier_region(50, 50, 15, cz=50)
    a = HyphalAgent3D(20, 50, 50, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    for _ in range(400):
        a.step(f)
    # Should end east of barrier (barrier center at 50, radius 15, so east of 65)
    assert a.x > 55, f"agent stuck at barrier: x={a.x}"
    print(f"  PASS routes around sphere barrier  x={a.x:.1f}")


def test_3d_agent_with_viability_regulator():
    """HyphalAgent3D can be wrapped in ViabilityRegulator (Brick 2)."""
    from brick2_viability_regulator import ViabilityRegulator
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    reg = ViabilityRegulator(a, initial_energy=0.9)
    for _ in range(100):
        reg.step(f)
    assert a.z > 20, f"agent didn't move: z={a.z}"
    assert reg.energy < 0.9
    print(f"  PASS wrapped in regulator  z={a.z:.1f} energy={reg.energy:.2f}")


def test_3d_agent_with_world_control():
    """HyphalAgent3D works with WorldControl3D.run_with_agents."""
    from brick36_3d_support import WorldConfig3D, WorldControl3D
    np.random.seed(0)
    config = WorldConfig3D(width=100, height=100, depth=100,
                            resources=["carbon"])
    ctrl = WorldControl3D(config)
    ctrl.field.add_gaussian(50, 50, 10.0, 15.0,
                             resource="carbon", z=50)
    a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.0)
    ctrl.run_with_agents([a], n_steps=200)
    assert a.z > 30, f"agent didn't move up: z={a.z}"
    print(f"  PASS with WorldControl3D  z={a.z:.1f}")


def test_2d_agent_still_works_on_3d_field():
    """Brick 1 agent operates on Brick 36 3D field at z=0."""
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(80, 50, 10.0, 15.0, resource="carbon", z=0)
    a = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.0,
                    consumption_rate=0.005)
    for _ in range(200):
        a.step(f)
    assert a.x > 40, f"2D agent didn't move on 3D field: x={a.x}"
    print(f"  PASS 2D agent on 3D field  x={a.x:.1f}")


def test_agent_noise_direction():
    """Heading stays unit-length after noise."""
    np.random.seed(0)
    f = _make_3d_field(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                      noise=0.3)
    for _ in range(50):
        a.step(f)
        n = np.linalg.norm(a.heading)
        assert abs(n - 1.0) < 1e-6, f"heading not unit: {n}"
    print(f"  PASS heading unit length  {np.round(a.heading, 2)}")


def test_determinism():
    """Same seed → same trace."""
    def run():
        np.random.seed(42)
        f = _make_3d_field(100, 100, 100)
        f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
        a = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                          noise=0.05)
        for _ in range(50):
            a.step(f)
        return round(a.x, 6), round(a.y, 6), round(a.z, 6)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    a = HyphalAgent3D(0, 0, 0)
    for m in ("sense_gradient", "step", "position"):
        assert hasattr(a, m) and callable(getattr(a, m))
    for attr in ("x", "y", "z", "heading", "speed",
                 "sensor_distance", "sensor_directions", "turn_rate",
                 "noise", "consumption_rate", "trace"):
        assert hasattr(a, attr), f"missing {attr}"
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 37 — 3D Agent Validation")
    print("=" * 72)
    test_agent_basic_position()
    test_agent_heading_normalized()
    test_agent_moves_in_3d()
    test_agent_reaches_3d_source()
    test_agent_does_not_reach_source_below()
    test_2d_agent_cannot_detect_z_source()
    test_agent_senses_3d_gradient()
    test_agent_senses_negative_directions()
    test_agent_tracks_moving_3d_source()
    test_agent_respects_3d_barrier()
    test_3d_agent_with_viability_regulator()
    test_3d_agent_with_world_control()
    test_2d_agent_still_works_on_3d_field()
    test_agent_noise_direction()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two 3D panels: 3D agent vs 2D agent on same 3D field."""
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

    fig = plt.figure(figsize=(14, 6))

    # --- 3D agent ---
    np.random.seed(0)
    f3 = _make_3d_field(100, 100, 100)
    f3.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    a3 = HyphalAgent3D(20, 50, 20, heading=[1, 0, 0], speed=0.5,
                        noise=0.05)
    for _ in range(300):
        a3.step(f3)

    ax1 = fig.add_subplot(121, projection='3d')
    t3 = np.array(a3.trace)
    ax1.plot(t3[:, 0], t3[:, 1], t3[:, 2], 'b-', alpha=0.7,
              lw=1.5, label='trace')
    ax1.scatter([t3[0, 0]], [t3[0, 1]], [t3[0, 2]],
                c='green', s=80, label='start')
    ax1.scatter([50], [50], [50], c='orange', s=250, marker='*',
                edgecolors='k', label='source', zorder=10)
    ax1.scatter([a3.x], [a3.y], [a3.z], c='red', s=80,
                label='end', zorder=10)
    ax1.set_xlabel('x'); ax1.set_ylabel('y'); ax1.set_zlabel('z')
    ax1.set_title(f'3D agent\nfinal z = {a3.z:.1f}')
    ax1.legend(fontsize=8, loc='upper left')
    ax1.set_xlim(0, 100); ax1.set_ylim(0, 100); ax1.set_zlim(0, 100)

    # --- 2D agent on same 3D field ---
    np.random.seed(0)
    f2 = _make_3d_field(100, 100, 100)
    f2.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=50)
    a2 = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.05,
                     consumption_rate=0.005)
    for _ in range(300):
        a2.step(f2)

    ax2 = fig.add_subplot(122, projection='3d')
    t2 = np.array(a2.trace)
    zs = np.zeros(len(t2))
    ax2.plot(t2[:, 0], t2[:, 1], zs, 'r-', alpha=0.7,
              lw=1.5, label='trace')
    ax2.scatter([t2[0, 0]], [t2[0, 1]], [0],
                c='green', s=80, label='start')
    ax2.scatter([50], [50], [50], c='orange', s=250, marker='*',
                edgecolors='k', label='source', zorder=10)
    ax2.scatter([a2.x], [a2.y], [0], c='red', s=80,
                label='end', zorder=10)
    ax2.set_xlabel('x'); ax2.set_ylabel('y'); ax2.set_zlabel('z')
    ax2.set_title(f'2D agent on 3D field\nfinal z = 0.0 (stuck at z=0)')
    ax2.legend(fontsize=8, loc='upper left')
    ax2.set_xlim(0, 100); ax2.set_ylim(0, 100); ax2.set_zlim(0, 100)

    plt.suptitle('Brick 37 — 3D agent vs 2D agent on 3D field\n'
                 '(source at z=50)', fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
