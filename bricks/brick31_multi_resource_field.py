"""
brick31_multi_resource_field.py
===============================
Brick 31 of the artificial mycelial network architecture.

Multi-resource field: a wrapper around multiple NutrientFields
(one per resource type).  Agents from Bricks 1-13 see the total
nutrient (sum across resources) — backward compatible.  Endpoints
from Bricks 14-30 can sample per-resource quantities, enabling
meaningful trade and allocation decisions.

Mechanism:
  - MultiResourceField wraps a dict {resource_name: NutrientField}
  - sample(x, y) → total across all resources (backward compat)
  - sample(x, y, "carbon") → carbon only
  - consume(x, y, amount) → proportional consumption (backward compat)
  - consume(x, y, amount, "carbon") → carbon only
  - add_gaussian(..., resource="carbon") → add to specific resource
  - add_gaussian(...) → add to all resources equally (backward compat)

Design principle: an existing agent (Bricks 1-13) operating on
MultiResourceField should behave identically to operating on
NutrientField.  Multi-resource is opt-in for protocol-layer code.

Dependency: brick1 (NutrientField).
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField


# ============================================================
# Brick 31: MultiResourceField
# ============================================================

class MultiResourceField:
    """A field with multiple resource types, each a NutrientField.

    Backward compatible with NutrientField's interface — `sample(x, y)`
    returns the total across all resources, `consume(x, y, amount)`
    consumes proportionally.  Resource-specific calls use the
    optional `resource` parameter.
    """

    def __init__(self, width, height, resolution=1.0, resources=None,
                 initial=0.0):
        self.width = width
        self.height = height
        self.resolution = resolution
        self.resources = (list(resources) if resources is not None
                          else ["carbon", "nitrogen"])
        self._fields = {
            r: NutrientField(width, height, resolution, initial=initial)
            for r in self.resources
        }

    # --------------------------------------------------------
    # Properties
    # --------------------------------------------------------
    @property
    def grid(self):
        """Sum of all resource grids.  Read-only computed property.
        For per-resource grids, use `resource_grid(name)`."""
        result = None
        for f in self._fields.values():
            if result is None:
                result = f.grid.copy()
            else:
                result = result + f.grid
        return result

    def resource_grid(self, resource):
        """Return the actual grid for a specific resource (mutable)."""
        return self._fields[resource].grid

    def resource_names(self):
        return list(self.resources)

    # --------------------------------------------------------
    # Sampling
    # --------------------------------------------------------
    def sample(self, x, y, resource=None):
        """Bilinear sample.  If resource is None, returns the sum
        across all resources.  Otherwise the named resource only."""
        if resource is None:
            return sum(f.sample(x, y) for f in self._fields.values())
        return self._fields[resource].sample(x, y)

    def sample_all(self, x, y):
        """Return dict {resource_name: value} at (x, y)."""
        return {r: f.sample(x, y) for r, f in self._fields.items()}

    # --------------------------------------------------------
    # Consumption
    # --------------------------------------------------------
    def consume(self, x, y, amount, resource=None):
        """Consume `amount`.  If resource is None, consumes
        proportionally from each resource.  Returns actual amount
        consumed (could be less than `amount` if field is depleted)."""
        if resource is None:
            total = self.sample(x, y)
            if total <= 0:
                return 0.0
            actual = 0.0
            for r, f in self._fields.items():
                share = f.sample(x, y) / total
                before = f.sample(x, y)
                f.consume(x, y, amount * share)
                after = f.sample(x, y)
                actual += (before - after)
            return actual
        else:
            f = self._fields[resource]
            before = f.sample(x, y)
            f.consume(x, y, amount)
            after = f.sample(x, y)
            return before - after

    # --------------------------------------------------------
    # Adding resources
    # --------------------------------------------------------
    def add_gaussian(self, cx, cy, amplitude, sigma, resource=None):
        """Add a gaussian source.  If resource is None, adds to ALL
        resources equally (so total becomes len(resources) * amplitude).
        If resource is specified, adds only to that resource."""
        if resource is None:
            for f in self._fields.values():
                f.add_gaussian(cx, cy, amplitude, sigma)
        else:
            self._fields[resource].add_gaussian(
                cx, cy, amplitude, sigma)

    def add_resource_gaussian(self, cx, cy, amplitude, sigma, resource):
        """Add gaussian to a specific resource (explicit form)."""
        self._fields[resource].add_gaussian(
            cx, cy, amplitude, sigma)

    # --------------------------------------------------------
    # Totals
    # --------------------------------------------------------
    def total(self, resource=None):
        """Total resource across the field (or per-resource)."""
        if resource is None:
            return sum(f.total_nutrient() for f in self._fields.values())
        return self._fields[resource].total_nutrient()

    def total_all(self):
        """Dict {resource: total}."""
        return {r: f.total_nutrient() for r, f in self._fields.items()}

    # --------------------------------------------------------
    # Noise injection (helper for tests / demos)
    # --------------------------------------------------------
    def add_noise(self, sigma, resource=None, seed=None):
        """Add gaussian noise to grid(s).  If resource is None,
        applies to all resources with independent noise.  Clips
        negatives to 0."""
        rng = np.random.RandomState(seed) if seed is not None else np.random
        if resource is None:
            for f in self._fields.values():
                f.grid += rng.normal(0, sigma, f.grid.shape)
                f.grid = np.clip(f.grid, 0.0, None)
        else:
            f = self._fields[resource]
            f.grid += rng.normal(0, sigma, f.grid.shape)
            f.grid = np.clip(f.grid, 0.0, None)


# ============================================================
# Validation Tests
# ============================================================

def test_default_resources():
    """Default resources = ['carbon', 'nitrogen']."""
    f = MultiResourceField(100, 100)
    assert f.resource_names() == ["carbon", "nitrogen"]
    print(f"  PASS default resources    {f.resource_names()}")


def test_custom_resources():
    """Custom resource list accepted."""
    f = MultiResourceField(100, 100,
                            resources=["carbon", "nitrogen", "water", "phosphorus"])
    assert f.resource_names() == ["carbon", "nitrogen", "water", "phosphorus"]
    print(f"  PASS custom resources     {len(f.resources)} resources")


def test_sample_total_and_per_resource():
    """sample() returns total; sample(resource=) returns specific."""
    f = MultiResourceField(100, 100)
    f.add_gaussian(50, 50, amplitude=1.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=2.0, sigma=10.0, resource="nitrogen")
    carbon = f.sample(50, 50, "carbon")
    nitrogen = f.sample(50, 50, "nitrogen")
    total = f.sample(50, 50)
    assert abs(carbon - 1.0) < 1e-6
    assert abs(nitrogen - 2.0) < 1e-6
    assert abs(total - 3.0) < 1e-6
    print(f"  PASS sample total + per   C={carbon:.2f} N={nitrogen:.2f} "
          f"total={total:.2f}")


def test_sample_all():
    """sample_all returns dict of all resources."""
    f = MultiResourceField(100, 100)
    f.add_gaussian(50, 50, amplitude=1.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=2.0, sigma=10.0, resource="nitrogen")
    all_vals = f.sample_all(50, 50)
    assert abs(all_vals["carbon"] - 1.0) < 1e-6
    assert abs(all_vals["nitrogen"] - 2.0) < 1e-6
    print(f"  PASS sample_all           { {k: round(v, 2) for k,v in all_vals.items()} }")


def test_consume_specific_resource():
    """consume(resource='carbon') only reduces carbon, not nitrogen."""
    f = MultiResourceField(100, 100)
    f.add_gaussian(50, 50, amplitude=1.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=2.0, sigma=10.0, resource="nitrogen")
    c_before = f.sample(50, 50, "carbon")
    n_before = f.sample(50, 50, "nitrogen")
    f.consume(50, 50, 0.5, resource="carbon")
    c_after = f.sample(50, 50, "carbon")
    n_after = f.sample(50, 50, "nitrogen")
    assert c_after < c_before, "carbon not consumed"
    assert abs(n_after - n_before) < 1e-9, \
        f"nitrogen affected: {n_before:.3f} -> {n_after:.3f}"
    print(f"  PASS consume specific     C {c_before:.2f}->{c_after:.2f} "
          f"N unchanged")


def test_consume_proportional():
    """consume() without resource consumes proportionally across resources."""
    f = MultiResourceField(100, 100)
    f.add_gaussian(50, 50, amplitude=1.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=2.0, sigma=10.0, resource="nitrogen")
    # Total = 3.0, C = 1.0, N = 2.0
    # Consume 0.3 → C loses 0.1, N loses 0.2
    f.consume(50, 50, 0.3)
    c_after = f.sample(50, 50, "carbon")
    n_after = f.sample(50, 50, "nitrogen")
    assert abs(c_after - 0.9) < 1e-3, f"C={c_after}"
    assert abs(n_after - 1.8) < 1e-3, f"N={n_after}"
    print(f"  PASS consume proportional C={c_after:.2f}, N={n_after:.2f}")


def test_add_gaussian_default_all():
    """add_gaussian without resource adds to all resources."""
    f = MultiResourceField(100, 100)
    f.add_gaussian(50, 50, amplitude=1.0, sigma=10.0)
    for r in f.resources:
        assert abs(f.sample(50, 50, r) - 1.0) < 1e-6, \
            f"{r}={f.sample(50, 50, r)}"
    print(f"  PASS gaussian to all      both resources at 1.0")


def test_grid_property_is_sum():
    """field.grid returns sum of all resources."""
    f = MultiResourceField(100, 100)
    f.add_gaussian(50, 50, amplitude=1.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=2.0, sigma=10.0, resource="nitrogen")
    grid = f.grid
    assert abs(grid[50, 50] - 3.0) < 1e-6, f"grid[50,50]={grid[50,50]}"
    print(f"  PASS grid is sum          grid[50,50]={grid[50,50]:.2f}")


def test_resource_grid_mutable():
    """resource_grid() returns mutable grid for direct manipulation."""
    f = MultiResourceField(100, 100)
    grid = f.resource_grid("carbon")
    grid[50, 50] = 5.0
    assert abs(f.sample(50, 50, "carbon") - 5.0) < 1e-9
    print(f"  PASS resource_grid mutable  set grid[50,50]=5.0, "
          f"sample=5.0")


def test_backward_compat_with_nutrient_agent():
    """A HyphalAgent from Brick 1 can operate on MultiResourceField
    as if it were NutrientField."""
    from brick1_hyphal_agent import HyphalAgent

    # Build a MultiResourceField with a source to the east
    f = MultiResourceField(100, 100)
    f.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)   # both resources

    agent = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.02,
                         consumption_rate=0.01)
    for _ in range(200):
        agent.step(f)

    assert agent.x > 40, \
        f"agent didn't chemotax: x={agent.x:.1f}"
    print(f"  PASS backward compat      agent x={agent.x:.1f}")


def test_totals():
    """total() and total_all() report totals correctly."""
    f = MultiResourceField(100, 100, resolution=1.0)
    f.add_gaussian(50, 50, amplitude=5.0, sigma=5.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=3.0, sigma=5.0, resource="nitrogen")
    c_total = f.total("carbon")
    n_total = f.total("nitrogen")
    all_total = f.total()
    all_dict = f.total_all()
    assert abs(all_total - (c_total + n_total)) < 1e-6
    assert abs(all_dict["carbon"] - c_total) < 1e-6
    assert abs(all_dict["nitrogen"] - n_total) < 1e-6
    print(f"  PASS totals               C={c_total:.1f} N={n_total:.1f} "
          f"total={all_total:.1f}")


def test_empty_field_depletion():
    """Consuming from an empty field returns 0."""
    f = MultiResourceField(100, 100, initial=0.0)
    consumed = f.consume(50, 50, 1.0)
    assert consumed == 0.0
    consumed_r = f.consume(50, 50, 1.0, resource="carbon")
    assert consumed_r == 0.0
    print(f"  PASS empty field          consumed=0.0")


def test_noise_per_resource():
    """add_noise affects only specified resource (or all if None)."""
    f = MultiResourceField(100, 100, initial=0.5)
    c_before = f.total("carbon")
    n_before = f.total("nitrogen")
    f.add_noise(sigma=0.5, resource="carbon", seed=0)
    c_after = f.total("carbon")
    n_after = f.total("nitrogen")
    assert c_after != c_before, "carbon noise didn't apply"
    assert abs(n_after - n_before) < 1e-9, "nitrogen should be untouched"
    print(f"  PASS noise per resource  carbon changed, nitrogen unchanged")


def test_meaningful_trade_setup():
    """Demonstrate: multi-resource field enables meaningful trade —
    tomato (prefers carbon), bean (prefers nitrogen), two resources."""
    f = MultiResourceField(100, 100)
    # Carbon source west, nitrogen source east
    f.add_gaussian(20, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_gaussian(80, 50, amplitude=10.0, sigma=10.0, resource="nitrogen")

    # A tomato at west sees rich carbon, poor nitrogen
    west_c = f.sample(20, 50, "carbon")
    west_n = f.sample(20, 50, "nitrogen")
    # A bean at east sees poor carbon, rich nitrogen
    east_c = f.sample(80, 50, "carbon")
    east_n = f.sample(80, 50, "nitrogen")

    assert west_c > 5 and west_n < 0.1, \
        f"west should be C-rich: C={west_c:.2f} N={west_n:.2f}"
    assert east_n > 5 and east_c < 0.1, \
        f"east should be N-rich: C={east_c:.2f} N={east_n:.2f}"
    print(f"  PASS meaningful trade    west: C={west_c:.1f} N={west_n:.1f}, "
          f"east: C={east_c:.1f} N={east_n:.1f}")


def test_determinism():
    """Same setup → same resource values."""
    def run():
        f = MultiResourceField(100, 100)
        f.add_gaussian(50, 50, amplitude=1.5, sigma=8.0, resource="carbon")
        f.add_gaussian(30, 40, amplitude=2.5, sigma=6.0, resource="nitrogen")
        f.consume(50, 50, 0.3)
        return (
            round(f.sample(50, 50, "carbon"), 6),
            round(f.sample(50, 50, "nitrogen"), 6),
            round(f.total(), 4),
        )
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    """Expected methods present."""
    f = MultiResourceField(100, 100)
    for m in ("sample", "sample_all", "consume", "add_gaussian",
              "add_resource_gaussian", "total", "total_all",
              "resource_names", "resource_grid", "add_noise"):
        assert hasattr(f, m) and callable(getattr(f, m)), f"missing {m}"
    for attr in ("width", "height", "resolution", "resources", "grid"):
        assert hasattr(f, attr)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 31 — Multi-Resource Field Validation")
    print("=" * 72)
    test_default_resources()
    test_custom_resources()
    test_sample_total_and_per_resource()
    test_sample_all()
    test_consume_specific_resource()
    test_consume_proportional()
    test_add_gaussian_default_all()
    test_grid_property_is_sum()
    test_resource_grid_mutable()
    test_backward_compat_with_nutrient_agent()
    test_totals()
    test_empty_field_depletion()
    test_noise_per_resource()
    test_meaningful_trade_setup()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two-panel visualization:
    Left:  carbon distribution (west-rich)
    Right: nitrogen distribution (east-rich)
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    f = MultiResourceField(100, 100)
    f.add_gaussian(20, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_gaussian(80, 50, amplitude=10.0, sigma=10.0, resource="nitrogen")
    f.add_gaussian(50, 50, amplitude=1.0, sigma=5.0)   # small commons

    for ax, res, cmap in [(axes[0], "carbon", "YlOrRd"),
                           (axes[1], "nitrogen", "YlGnBu")]:
        im = ax.imshow(f.resource_grid(res).T, origin="lower",
                       extent=[0, 100, 0, 100], cmap=cmap)
        plt.colorbar(im, ax=ax, label=res)
        ax.set_xlabel("x"); ax.set_ylabel("y")
        ax.set_title(f"{res} distribution")
        ax.set_aspect("equal")

    plt.suptitle("Brick 31 — Multi-Resource Field "
                 "(carbon west, nitrogen east)",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
