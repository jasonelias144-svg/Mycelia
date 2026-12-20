"""
brick32_terrain_field.py
========================
Brick 32 of the artificial mycelial network architecture.

Terrain & barriers: a TerrainField wraps MultiResourceField and
adds a per-cell terrain multiplier.  Terrain multiplies the sampled
signal — agents see reduced signal in hard terrain and zero signal
at impassable barriers.

  - terrain(x, y) → bilinear sample of terrain grid
  - sample(x, y, resource) → raw nutrient * terrain
  - raw_sample(x, y, resource) → raw nutrient (unmodified)
  - consume(x, y, amount, resource) → consumes from raw
  - add_barrier_segment(x1, y1, x2, y2, thickness)
  - add_barrier_region(cx, cy, radius)
  - add_terrain_region(cx, cy, radius, value)
  - terrain_grid() → mutable grid

Backward compat: TerrainField with terrain=1.0 everywhere behaves
identically to MultiResourceField (and NutrientField via that).

Dependency: brick1 (NutrientField), brick31 (MultiResourceField).
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick31_multi_resource_field import MultiResourceField


# ============================================================
# Brick 32: TerrainField
# ============================================================

class TerrainField(MultiResourceField):
    """MultiResourceField + per-cell terrain multiplier."""

    def __init__(self, width, height, resolution=1.0, resources=None,
                 initial=0.0, initial_terrain=1.0):
        super().__init__(width, height, resolution,
                          resources=resources, initial=initial)
        ref = self._fields[self.resources[0]]
        self._terrain = np.full(
            (ref.nx, ref.ny), initial_terrain, dtype=float)

    # --------------------------------------------------------
    # Properties
    # --------------------------------------------------------
    @property
    def nx(self):
        return self._fields[self.resources[0]].nx

    @property
    def ny(self):
        return self._fields[self.resources[0]].ny

    def terrain_grid(self):
        """Mutable terrain grid."""
        return self._terrain

    # --------------------------------------------------------
    # Terrain sampling (bilinear)
    # --------------------------------------------------------
    def terrain(self, x, y):
        """Bilinear sample of terrain multiplier at (x, y)."""
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        i0, j0 = int(np.floor(gx)), int(np.floor(gy))
        i1 = min(i0 + 1, self.nx - 1)
        j1 = min(j0 + 1, self.ny - 1)
        fx = gx - i0
        fy = gy - j0
        return float(
            self._terrain[i0, j0] * (1 - fx) * (1 - fy) +
            self._terrain[i1, j0] * fx * (1 - fy) +
            self._terrain[i0, j1] * (1 - fx) * fy +
            self._terrain[i1, j1] * fx * fy
        )

    # --------------------------------------------------------
    # Sampling (terrain-modified)
    # --------------------------------------------------------
    def sample(self, x, y, resource=None):
        """Terrain-modified sample.  Agent sees raw * terrain."""
        t = self.terrain(x, y)
        if resource is None:
            return sum(f.sample(x, y) for f in self._fields.values()) * t
        return self._fields[resource].sample(x, y) * t

    def sample_all(self, x, y):
        """Terrain-modified dict {resource: value}."""
        t = self.terrain(x, y)
        return {r: f.sample(x, y) * t for r, f in self._fields.items()}

    # --------------------------------------------------------
    # Raw sampling (terrain-unmodified)
    # --------------------------------------------------------
    def raw_sample(self, x, y, resource=None):
        return super().sample(x, y, resource)

    def raw_sample_all(self, x, y):
        return {r: f.sample(x, y) for r, f in self._fields.items()}

    # --------------------------------------------------------
    # Consumption (uses raw — terrain doesn't affect)
    # --------------------------------------------------------
    def consume(self, x, y, amount, resource=None):
        """Consume from raw nutrient.  Terrain is a movement barrier,
        not a resource barrier."""
        return super().consume(x, y, amount, resource)

    # --------------------------------------------------------
    # Terrain manipulation
    # --------------------------------------------------------
    def _grid_xy(self):
        xs = np.arange(self.nx) * self.resolution
        ys = np.arange(self.ny) * self.resolution
        return np.meshgrid(xs, ys, indexing='ij')

    def add_barrier_region(self, cx, cy, radius):
        """Set terrain=0 in a circular region."""
        X, Y = self._grid_xy()
        mask = (X - cx) ** 2 + (Y - cy) ** 2 <= radius ** 2
        self._terrain[mask] = 0.0

    def add_terrain_region(self, cx, cy, radius, value):
        """Set terrain=value in a circular region."""
        X, Y = self._grid_xy()
        mask = (X - cx) ** 2 + (Y - cy) ** 2 <= radius ** 2
        self._terrain[mask] = float(value)

    def add_barrier_segment(self, x1, y1, x2, y2, thickness=3.0):
        """Set terrain=0 along a line segment.  Thickness is barrier
        width in grid units."""
        X, Y = self._grid_xy()
        dx, dy = x2 - x1, y2 - y1
        seg_len_sq = dx * dx + dy * dy
        if seg_len_sq < 1e-12:
            dist_sq = (X - x1) ** 2 + (Y - y1) ** 2
        else:
            t = np.clip(((X - x1) * dx + (Y - y1) * dy) / seg_len_sq,
                        0, 1)
            proj_x = x1 + t * dx
            proj_y = y1 + t * dy
            dist_sq = (X - proj_x) ** 2 + (Y - proj_y) ** 2
        radius = thickness / 2.0
        mask = dist_sq <= radius * radius
        self._terrain[mask] = 0.0

    def set_terrain(self, x, y, value):
        """Set terrain at a single cell (rounded to grid)."""
        i = int(round(x / self.resolution))
        j = int(round(y / self.resolution))
        if 0 <= i < self.nx and 0 <= j < self.ny:
            self._terrain[i, j] = float(value)


# ============================================================
# Validation Tests
# ============================================================

def test_default_terrain():
    """Default terrain = 1.0 everywhere."""
    f = TerrainField(100, 100)
    assert f.terrain(50, 50) == 1.0
    assert f.terrain(0, 0) == 1.0
    assert f.terrain(100, 100) == 1.0
    print(f"  PASS default terrain      all 1.0")


def test_custom_initial_terrain():
    """initial_terrain sets grid default."""
    f = TerrainField(100, 100, initial_terrain=0.5)
    assert f.terrain(50, 50) == 0.5
    print(f"  PASS custom initial       terrain=0.5")


def test_terrain_bilinear():
    """Bilinear interpolation at non-grid points."""
    f = TerrainField(100, 100)
    # Set two adjacent cells
    f.set_terrain(50, 50, 1.0)
    f.set_terrain(51, 50, 0.0)
    # At (50.5, 50) halfway → 0.5
    t = f.terrain(50.5, 50)
    assert abs(t - 0.5) < 1e-6, f"t={t}"
    print(f"  PASS bilinear             terrain(50.5,50)={t:.3f}")


def test_sample_is_terrain_modified():
    """sample() = raw * terrain."""
    f = TerrainField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    raw = f.raw_sample(50, 50, "carbon")
    assert abs(raw - 10.0) < 1e-3
    f.set_terrain(50, 50, 0.5)
    modified = f.sample(50, 50, "carbon")
    assert abs(modified - 5.0) < 0.05, f"modified={modified}"
    print(f"  PASS sample terrain-mod   raw={raw:.2f} mod={modified:.2f}")


def test_raw_sample_unmodified():
    """raw_sample() ignores terrain."""
    f = TerrainField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.set_terrain(50, 50, 0.5)
    raw = f.raw_sample(50, 50, "carbon")
    assert abs(raw - 10.0) < 1e-3, f"raw={raw}"
    print(f"  PASS raw unmodified       raw={raw:.2f}")


def test_consume_unaffected_by_terrain():
    """consume() uses raw nutrient — terrain doesn't affect."""
    f = TerrainField(100, 100)
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.set_terrain(50, 50, 0.5)
    raw_before = f.raw_sample(50, 50, "carbon")
    f.consume(50, 50, 1.0, resource="carbon")
    raw_after = f.raw_sample(50, 50, "carbon")
    assert raw_after < raw_before - 0.9, \
        f"consumption too small: {raw_before:.2f} -> {raw_after:.2f}"
    print(f"  PASS consume unaffected  {raw_before:.2f} -> {raw_after:.2f}")


def test_barrier_region():
    """add_barrier_region sets terrain=0 inside circle."""
    f = TerrainField(100, 100)
    f.add_barrier_region(50, 50, 10)
    assert f.terrain(50, 50) == 0.0
    assert f.terrain(55, 50) == 0.0
    assert f.terrain(70, 70) > 0.9
    print(f"  PASS barrier region      inside=0, outside>0.9")


def test_terrain_region_value():
    """add_terrain_region sets terrain=value."""
    f = TerrainField(100, 100)
    f.add_terrain_region(50, 50, 10, 0.3)
    assert abs(f.terrain(50, 50) - 0.3) < 1e-6
    assert f.terrain(70, 70) == 1.0
    print(f"  PASS terrain region      region=0.3, outside=1.0")


def test_barrier_segment():
    """add_barrier_segment sets terrain=0 along line."""
    f = TerrainField(100, 100)
    f.add_barrier_segment(50, 20, 50, 80, thickness=3.0)
    assert f.terrain(50, 50) == 0.0     # on the line
    assert f.terrain(50, 20) == 0.0     # endpoint
    assert f.terrain(50, 80) == 0.0     # endpoint
    assert f.terrain(30, 50) > 0.9     # west of barrier
    assert f.terrain(70, 50) > 0.9     # east of barrier
    print(f"  PASS barrier segment     on-line=0, off-line>0.9")


def test_barrier_blocks_signal():
    """A barrier cell's sample is 0 (raw * terrain)."""
    f = TerrainField(100, 100)
    f.add_gaussian(60, 50, amplitude=10.0, sigma=15.0)
    f.add_barrier_segment(50, 0, 50, 100, thickness=3.0)
    # At barrier cell: sample should be ~0
    s = f.sample(50, 50)
    assert s < 0.5, f"sample at barrier={s}"
    # Before barrier: sample should be positive
    s_before = f.sample(40, 50)
    assert s_before > 0.5, f"sample before barrier={s_before}"
    # After barrier: sample should be positive (nutrient exists there)
    s_after = f.sample(60, 50)
    assert s_after > 5.0, f"sample after barrier={s_after}"
    print(f"  PASS barrier blocks      at={s:.2f} before={s_before:.2f} "
          f"after={s_after:.2f}")


def test_agent_routes_around_barrier():
    """Brick 1 agent routes around barrier to reach source."""
    np.random.seed(0)
    f = TerrainField(100, 100)
    f.add_gaussian(60, 50, amplitude=10.0, sigma=20.0)
    f.add_barrier_segment(50, 40, 50, 60, thickness=3.0)

    agent = HyphalAgent(40, 50, heading=0.0, speed=0.5, noise=0.0,
                         consumption_rate=0.005)
    for _ in range(500):
        agent.step(f)

    assert agent.x > 52, \
        f"agent didn't cross barrier: x={agent.x:.1f}, y={agent.y:.1f}"
    print(f"  PASS routes around       final=({agent.x:.1f}, {agent.y:.1f})")


def test_agent_blocked_by_full_wall():
    """Full wall blocks agent completely."""
    np.random.seed(0)
    f = TerrainField(100, 100)
    f.add_gaussian(60, 50, amplitude=10.0, sigma=20.0)
    f.add_barrier_segment(50, 0, 50, 100, thickness=3.0)

    agent = HyphalAgent(40, 50, heading=0.0, speed=0.5, noise=0.0,
                         consumption_rate=0.005)
    for _ in range(300):
        agent.step(f)

    assert agent.x < 49, \
        f"agent crossed wall: x={agent.x:.1f}, y={agent.y:.1f}"
    print(f"  PASS blocked by wall     final=({agent.x:.1f}, {agent.y:.1f})")


def test_backward_compat_no_terrain():
    """With no terrain set, behavior = MultiResourceField."""
    f1 = TerrainField(100, 100)
    f2 = MultiResourceField(100, 100)
    for f in (f1, f2):
        f.add_gaussian(50, 50, amplitude=5.0, sigma=10.0, resource="carbon")
        f.add_gaussian(50, 50, amplitude=3.0, sigma=10.0, resource="nitrogen")
    # Both should sample identically
    assert abs(f1.sample(50, 50) - f2.sample(50, 50)) < 1e-9
    assert abs(f1.sample(50, 50, "carbon") -
               f2.sample(50, 50, "carbon")) < 1e-9
    print(f"  PASS backward compat     identical samples")


def test_backward_compat_agent():
    """Brick 1 agent on TerrainField (default) behaves like NutrientField."""
    np.random.seed(0)
    f1 = TerrainField(100, 100)
    f2 = MultiResourceField(100, 100)
    for f in (f1, f2):
        f.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)

    agent1 = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.0,
                          consumption_rate=0.005)
    agent2 = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.0,
                          consumption_rate=0.005)
    for _ in range(200):
        agent1.step(f1)
        agent2.step(f2)

    assert abs(agent1.x - agent2.x) < 0.5, \
        f"agents diverged: {agent1.x:.2f} vs {agent2.x:.2f}"
    print(f"  PASS backward compat     agents match: "
          f"{agent1.x:.2f} vs {agent2.x:.2f}")


def test_determinism():
    """Same setup → same terrain samples."""
    def run():
        f = TerrainField(100, 100)
        f.add_gaussian(50, 50, amplitude=1.5, sigma=8.0)
        f.add_barrier_segment(40, 40, 60, 60, thickness=3.0)
        return (
            round(f.terrain(50, 50), 6),
            round(f.sample(50, 50), 6),
            round(f.sample(40, 60), 6),
        )
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    """Expected methods present."""
    f = TerrainField(100, 100)
    for m in ("terrain", "terrain_grid", "sample", "raw_sample",
              "sample_all", "raw_sample_all", "consume",
              "add_barrier_region", "add_barrier_segment",
              "add_terrain_region", "set_terrain"):
        assert hasattr(f, m) and callable(getattr(f, m)), f"missing {m}"
    for attr in ("width", "height", "resolution", "resources",
                 "nx", "ny"):
        assert hasattr(f, attr), f"missing {attr}"
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 32 — Terrain & Barriers Validation")
    print("=" * 72)
    test_default_terrain()
    test_custom_initial_terrain()
    test_terrain_bilinear()
    test_sample_is_terrain_modified()
    test_raw_sample_unmodified()
    test_consume_unaffected_by_terrain()
    test_barrier_region()
    test_terrain_region_value()
    test_barrier_segment()
    test_barrier_blocks_signal()
    test_agent_routes_around_barrier()
    test_agent_blocked_by_full_wall()
    test_backward_compat_no_terrain()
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
    """Two panels: with barrier (agent routes around) vs without barrier."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    scenarios = [
        ("No barrier (control)", False),
        ("With barrier", True),
    ]
    for ax, (label, has_barrier) in zip(axes, scenarios):
        np.random.seed(0)
        f = TerrainField(100, 100)
        f.add_gaussian(60, 50, amplitude=10.0, sigma=20.0)
        if has_barrier:
            f.add_barrier_segment(50, 40, 50, 60, thickness=3.0)

        agent = HyphalAgent(40, 50, heading=0.0, speed=0.5, noise=0.0,
                             consumption_rate=0.005)
        for _ in range(400):
            agent.step(f)

        # Plot terrain
        ax.imshow(f.terrain_grid().T, origin="lower",
                   extent=[0, 100, 0, 100], cmap="terrain",
                   vmin=0.0, vmax=1.2, alpha=0.7)

        # Overlay nutrient (raw) as contour
        xs = np.linspace(0, 100, 50)
        ys = np.linspace(0, 100, 50)
        X, Y = np.meshgrid(xs, ys)
        # Compute raw nutrient at each grid point
        carbon_field = f._fields["carbon"]
        Z = carbon_field.grid.T
        ax.contour(np.linspace(0, 100, Z.shape[0]),
                    np.linspace(0, 100, Z.shape[1]),
                    Z, levels=5, colors="black", alpha=0.3, linewidths=0.5)

        # Agent path
        trace = np.array(agent.trace)
        ax.plot(trace[:, 0], trace[:, 1], color="darkblue", lw=2,
                 alpha=0.9, label="agent path")
        ax.scatter([trace[0, 0]], [trace[0, 1]], c="green", s=100,
                    edgecolors="k", zorder=5, label="start")
        ax.scatter([trace[-1, 0]], [trace[-1, 1]], c="red", s=100,
                    edgecolors="k", zorder=5, label="end")

        ax.set_xlim(0, 100); ax.set_ylim(0, 100)
        ax.set_aspect("equal")
        ax.set_title(f"{label}\n"
                      f"final=({agent.x:.1f}, {agent.y:.1f})")
        ax.set_xlabel("x"); ax.set_ylabel("y")
        ax.legend(fontsize=8, loc="upper left")

    plt.suptitle("Brick 32 — Terrain & Barriers "
                  "(agent routes around barrier)", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
