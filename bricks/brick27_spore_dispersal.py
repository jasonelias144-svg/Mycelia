"""
brick27_spore_dispersal.py
==========================
Brick 27 of the artificial mycelial network architecture.

Spores — dispersal + serialization.

A spore is a serialized snapshot of a mycelium's state that can
travel across the environment, survive dormancy, and germinate
into a new colony.  It carries:

  - Species reference (genetic: fixed parameters)
  - directional_bias (learned: Brick 3 memory)
  - stress_priming (learned: Brick 3 memory)
  - Lineage metadata (parent_id, generation, creation_step)

NOT carried (regenerated on germination):
  - Colony structure (tree, conductance, clusters)
  - Current energy/integrity
  - Trust, rate_history (protocol-layer state — would be
    "epigenetic" and is excluded for simplicity)

Mutation applies to learned state only — species parameters are
fixed.  This is Lamarckian inheritance (acquired characteristics
are inherited) plus variation, which is MORE powerful than
biological Darwinian inheritance and enables new evolutionary
dynamics.

Dependency: brick1 (HyphalAgent, NutrientField), brick2
(ViabilityRegulator), brick3 (StructuralMemory).
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import HyphalAgent, NutrientField
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory


# ============================================================
# Brick 27a: Spore
# ============================================================

class Spore:
    """A serialized snapshot of a mycelium's state.

    Carries learned state (directional_bias, stress_priming) +
    species reference.  Can survive dormancy, disperse across the
    environment, and germinate to create a new StructuralMemory.
    """

    def __init__(self, species, directional_bias, stress_priming,
                 x, y, parent_id, generation, creation_step=0,
                 viability=1.0, dormant=True, mutation_accumulated=0.0):
        self.species = species
        self.directional_bias = np.array(
            directional_bias, dtype=float, copy=True)
        self.stress_priming = float(stress_priming)
        self.x = float(x)
        self.y = float(y)
        self.parent_id = parent_id
        self.generation = int(generation)
        self.creation_step = int(creation_step)
        self.viability = float(viability)
        self.dormant = bool(dormant)
        self.mutation_accumulated = float(mutation_accumulated)
        self.dead = False
        self.germinated = False

    # --------------------------------------------------------
    # Mutation (learned state only)
    # --------------------------------------------------------
    def mutate(self, rate=0.05, rng=None):
        """Apply small mutation to directional_bias and stress_priming.
        Species parameters are fixed."""
        if rate <= 0:
            return
        if rng is None:
            rng = np.random
        noise = rng.normal(0, rate, size=self.directional_bias.shape)
        self.directional_bias += noise
        self.mutation_accumulated += float(np.sum(np.abs(noise)))
        self.stress_priming += rng.normal(0, rate * 0.1)
        self.stress_priming = float(np.clip(self.stress_priming, 0.0, 1.0))

    # --------------------------------------------------------
    # Aging
    # --------------------------------------------------------
    def step(self, dt=1.0, active_decay=0.01, dormant_decay=0.0001):
        """Age the spore.  Dormant spores decay much slower."""
        if self.germinated or self.dead:
            return
        decay = dormant_decay if self.dormant else active_decay
        self.viability -= decay * dt
        if self.viability <= 0:
            self.viability = 0.0
            self.dead = True

    def is_viable(self):
        return self.viability > 0 and not self.dead and not self.germinated

    # --------------------------------------------------------
    # Germination
    # --------------------------------------------------------
    def germinate(self, initial_energy=0.5, noise=0.02, speed=0.5,
                  heading=0.0):
        """Create a new StructuralMemory from this spore's state.

        Returns None if the spore is already germinated or dead.
        The germinated mem inherits directional_bias and
        stress_priming; its generation is one more than the spore's.
        """
        if not self.is_viable():
            return None
        agent = HyphalAgent(self.x, self.y, heading=heading,
                             speed=speed, noise=noise)
        reg = ViabilityRegulator(agent, initial_energy=initial_energy)
        mem = StructuralMemory(reg)
        mem.directional_bias[:] = self.directional_bias.copy()
        mem.stress_priming = self.stress_priming
        mem.agent_id = 0
        mem.parent_id = self.parent_id
        mem.generation = self.generation + 1
        self.germinated = True
        return mem


# ============================================================
# Brick 27b: SporeField
# ============================================================

class SporeField:
    """A container of spores with lifecycle management."""

    def __init__(self, active_decay=0.01, dormant_decay=0.0001):
        self.spores = []
        self.active_decay = float(active_decay)
        self.dormant_decay = float(dormant_decay)

    def add(self, spore):
        self.spores.append(spore)
        return spore

    def step(self, dt=1.0, nutrient_field=None, dormancy_threshold=0.1):
        """Age spores.  If nutrient_field given, set dormancy based
        on local nutrient availability — spores stay dormant in
        barren regions and wake in rich ones."""
        for s in self.spores:
            if nutrient_field is not None:
                nut = nutrient_field.sample(s.x, s.y)
                s.dormant = (nut < dormancy_threshold)
            s.step(dt, self.active_decay, self.dormant_decay)
        self.spores = [s for s in self.spores if not s.dead]

    def viable_count(self):
        return sum(1 for s in self.spores if s.is_viable())

    def total(self):
        return len(self.spores)

    def ready_to_germinate(self, nutrient_field, threshold=0.3):
        """Spores at positions with enough nutrient to support
        germination."""
        ready = []
        for s in self.spores:
            if not s.is_viable():
                continue
            nut = nutrient_field.sample(s.x, s.y)
            if nut >= threshold:
                ready.append(s)
        return ready

    def disperse(self, displacement_std=10.0, rng=None):
        """Random dispersal: gaussian jitter applied to every spore."""
        if rng is None:
            rng = np.random
        for s in self.spores:
            s.x += rng.normal(0, displacement_std)
            s.y += rng.normal(0, displacement_std)


# ============================================================
# Sporulation and germination helpers
# ============================================================

def sporulate(source_mem, spore_field, x=None, y=None, species=None,
              mutation_rate=0.05, cost=0.3, dormant=True, force=False):
    """Create and add a spore from a StructuralMemory.

    Requires energy >= cost (unless force=True).
    Returns the new spore or None if not enough energy.
    """
    if not force:
        if source_mem.regulator.energy < cost:
            return None
    spore = Spore(
        species=species,
        directional_bias=source_mem.directional_bias.copy(),
        stress_priming=source_mem.stress_priming,
        x=x if x is not None else source_mem.x,
        y=y if y is not None else source_mem.y,
        parent_id=getattr(source_mem, "agent_id", -1),
        generation=getattr(source_mem, "generation", 0),
        dormant=dormant,
    )
    spore.mutate(rate=mutation_rate)
    source_mem.regulator.energy = max(
        0.0, source_mem.regulator.energy - cost)
    spore_field.add(spore)
    return spore


def germinate_colony(spore, branch_prob=0.06, bias_threshold=0.20,
                     max_population=200, initial_energy=0.5):
    """Create a new Mycelium from a spore."""
    from brick4_branching_controller import Mycelium
    mem = spore.germinate(initial_energy=initial_energy)
    if mem is None:
        return None
    return Mycelium(mem, branch_prob=branch_prob,
                    bias_threshold=bias_threshold,
                    max_population=max_population)


# ============================================================
# Test helpers
# ============================================================

def _make_mem(x=50, y=50, heading=0.0, noise=0.0, energy=0.9):
    agent = HyphalAgent(x, y, heading=heading, speed=0.5, noise=noise)
    reg = ViabilityRegulator(agent, initial_energy=energy)
    mem = StructuralMemory(reg)
    mem.agent_id = 0
    mem.generation = 0
    return mem


def _noisy_field(seed, source=(70, 70), noise_sigma=3.0):
    np.random.seed(seed)
    field = NutrientField(100, 100, initial=0.0)
    rng = np.random.RandomState(seed)
    field.grid += rng.normal(0, noise_sigma, field.grid.shape)
    field.grid = np.clip(field.grid, 0.0, None)
    field.add_gaussian(source[0], source[1], amplitude=10.0, sigma=15.0)
    return field


# ============================================================
# Validation Tests
# ============================================================

def test_sporulate_requires_energy():
    """Parent with insufficient energy can't sporulate."""
    mem = _make_mem(energy=0.2)
    sf = SporeField()
    spore = sporulate(mem, sf, cost=0.5)
    assert spore is None, "should fail with insufficient energy"
    assert sf.total() == 0
    print(f"  PASS insufficient energy  spore=None")


def test_sporulate_costs_energy():
    """Sporulating deducts cost from parent."""
    mem = _make_mem(energy=0.9)
    e_before = mem.regulator.energy
    sf = SporeField()
    spore = sporulate(mem, sf, cost=0.3, mutation_rate=0.0)
    assert spore is not None
    assert abs(mem.regulator.energy - (e_before - 0.3)) < 1e-9, \
        f"parent E={mem.regulator.energy}"
    print(f"  PASS sporulation costs    {e_before:.2f} -> "
          f"{mem.regulator.energy:.2f}")


def test_spore_carries_parent_bias():
    """Spore inherits parent's directional_bias (with mutation=0)."""
    mem = _make_mem()
    mem.directional_bias[:] = [0.0, 0.2, 0.0, 1.5, 0.0]
    sf = SporeField()
    spore = sporulate(mem, sf, mutation_rate=0.0)
    assert np.allclose(spore.directional_bias,
                       mem.directional_bias, atol=1e-9), \
        f"bias mismatch: {spore.directional_bias} vs {mem.directional_bias}"
    print(f"  PASS parent bias carried  bias={spore.directional_bias}")


def test_spore_mutation_changes_bias():
    """Mutation (rate=0.1) perturbs bias."""
    mem = _make_mem()
    mem.directional_bias[:] = 0.0
    sf = SporeField()
    np.random.seed(0)
    spore = sporulate(mem, sf, mutation_rate=0.1)
    assert np.any(spore.directional_bias != 0.0), \
        "mutation had no effect"
    assert spore.mutation_accumulated > 0.0
    print(f"  PASS mutation changes bias  max|b|="
          f"{np.max(np.abs(spore.directional_bias)):.3f}, "
          f"accumulated={spore.mutation_accumulated:.3f}")


def test_spore_viability_decays():
    """Active spore viability drops over time."""
    mem = _make_mem()
    sf = SporeField()
    spore = sporulate(mem, sf, dormant=False)
    v0 = spore.viability
    for _ in range(50):
        spore.step(dt=1.0, active_decay=0.01, dormant_decay=0.0001)
    assert spore.viability < v0, "viability didn't decay"
    assert spore.viability < 0.6, f"decay too slow: {spore.viability}"
    print(f"  PASS viability decays     {v0:.2f} -> {spore.viability:.2f} in 50 steps")


def test_dormant_spore_slow_decay():
    """Dormant spore decays 100x slower than active."""
    mem = _make_mem()
    sf = SporeField()
    dormant_spore = sporulate(mem, sf, dormant=True)
    mem2 = _make_mem()
    active_spore = sporulate(mem2, sf, dormant=False)
    for _ in range(50):
        dormant_spore.step(dt=1.0, active_decay=0.01, dormant_decay=0.0001)
        active_spore.step(dt=1.0, active_decay=0.01, dormant_decay=0.0001)
    assert dormant_spore.viability > active_spore.viability + 0.4, \
        f"dormant={dormant_spore.viability:.2f}, active={active_spore.viability:.2f}"
    print(f"  PASS dormant slow decay   dormant={dormant_spore.viability:.3f} "
          f"> active={active_spore.viability:.3f}")


def test_spore_germinates_to_mem():
    """germinate() returns a StructuralMemory at spore's position."""
    mem = _make_mem(x=50, y=50)
    mem.directional_bias[:] = [0.0, 0.0, 0.0, 0.8, 0.0]
    sf = SporeField()
    spore = sporulate(mem, sf, mutation_rate=0.0, x=60, y=40)
    child = spore.germinate()
    assert child is not None
    assert abs(child.x - 60) < 1e-9
    assert abs(child.y - 40) < 1e-9
    assert np.allclose(child.directional_bias, [0.0, 0.0, 0.0, 0.8, 0.0])
    print(f"  PASS germinates to mem    at ({child.x:.0f},{child.y:.0f})")


def test_germination_inherits_generation():
    """Child's generation = spore's generation + 1."""
    mem = _make_mem()
    mem.generation = 3
    sf = SporeField()
    spore = sporulate(mem, sf, mutation_rate=0.0)
    assert spore.generation == 3, f"spore gen={spore.generation}"
    child = spore.germinate()
    assert child.generation == 4, f"child gen={child.generation}"
    print(f"  PASS generation inherits  parent gen=3, spore gen=3, "
          f"child gen={child.generation}")


def test_germination_inherits_bias():
    """Child mem inherits bias from spore."""
    mem = _make_mem()
    mem.directional_bias[:] = [0.0, 0.0, 0.0, 1.2, 0.0]
    sf = SporeField()
    spore = sporulate(mem, sf, mutation_rate=0.0)
    child = spore.germinate()
    assert np.allclose(child.directional_bias,
                       [0.0, 0.0, 0.0, 1.2, 0.0])
    print(f"  PASS bias inherited       child bias[3]={child.directional_bias[3]:.2f}")


def test_spore_field_ages_spores():
    """SporeField.step ages all spores and removes dead."""
    sf = SporeField(active_decay=0.5)   # aggressive decay for test
    mem = _make_mem()
    for _ in range(3):
        mem.regulator.energy = 0.9
        sporulate(mem, sf, dormant=False, mutation_rate=0.0)
    assert sf.total() == 3
    for _ in range(5):   # 5 * 0.5 = 2.5 viability drop, all dead
        sf.step(dt=1.0)
    assert sf.total() == 0, f"dead spores not removed: {sf.total()}"
    print(f"  PASS field ages spores    all dead after 5 aggressive steps")


def test_spore_field_dormancy_from_nutrient():
    """SporeField.step sets dormancy based on local nutrient."""
    sf = SporeField()
    mem = _make_mem(x=20, y=20, energy=0.9)
    spore = sporulate(mem, sf, dormant=False, mutation_rate=0.0)

    # Barren field at (20, 20): should become dormant
    barren = NutrientField(100, 100, initial=0.0)
    sf.step(dt=1.0, nutrient_field=barren)
    assert spore.dormant, "should be dormant in barren field"

    # Rich field at (20, 20): should become active
    rich = NutrientField(100, 100, initial=0.0)
    rich.add_gaussian(20, 20, amplitude=10.0, sigma=5.0)
    sf.step(dt=1.0, nutrient_field=rich)
    assert not spore.dormant, "should be active in rich field"
    print(f"  PASS dormancy from field  barren->dormant, rich->active")


def test_ready_to_germinate():
    """ready_to_germinate filters by nutrient threshold."""
    sf = SporeField()
    # Spore in rich area
    mem1 = _make_mem(x=20, y=20, energy=0.9)
    spore_rich = sporulate(mem1, sf, mutation_rate=0.0,
                            x=20, y=20, dormant=False)
    # Spore in barren area
    mem2 = _make_mem(x=80, y=80, energy=0.9)
    spore_barren = sporulate(mem2, sf, mutation_rate=0.0,
                              x=80, y=80, dormant=False)

    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(20, 20, amplitude=10.0, sigma=10.0)  # source near spore 1

    ready = sf.ready_to_germinate(field, threshold=0.3)
    assert spore_rich in ready, "rich spore not ready"
    assert spore_barren not in ready, "barren spore wrongly ready"
    print(f"  PASS ready to germinate   {len(ready)} of 2 ready")


def test_dispersal_moves_spores():
    """disperse() jitters spore positions."""
    sf = SporeField()
    mem = _make_mem(x=50, y=50)
    spore = sporulate(mem, sf, mutation_rate=0.0, x=50, y=50)
    x0, y0 = spore.x, spore.y
    np.random.seed(42)
    sf.disperse(displacement_std=10.0)
    moved = np.hypot(spore.x - x0, spore.y - y0)
    assert moved > 0, "no movement"
    print(f"  PASS dispersal            moved {moved:.1f} units")


def test_spore_born_learns_faster():
    """Spore-born agent with inherited bias reaches source faster
    than a fresh agent in a noisy field."""
    # Parent with strong bias toward +pi/4 (NE)
    parent = _make_mem(x=20, y=20, noise=0.0)
    parent.directional_bias[:] = [0.0, 0.0, 0.0, 2.0, 0.0]

    sf = SporeField()
    spore = sporulate(parent, sf, mutation_rate=0.0)
    child = spore.germinate(noise=0.0)

    fresh = _make_mem(x=20, y=20, noise=0.0)

    # Same noisy field with source at (70, 70) (northeast)
    field_child = _noisy_field(seed=42, source=(70, 70), noise_sigma=3.0)
    field_fresh = _noisy_field(seed=42, source=(70, 70), noise_sigma=3.0)

    for _ in range(150):
        child.step(field_child)
        fresh.step(field_fresh)

    d_child = np.hypot(child.x - 70, child.y - 70)
    d_fresh = np.hypot(fresh.x - 70, fresh.y - 70)
    assert d_child < d_fresh, \
        f"spore-born {d_child:.1f} not closer than fresh {d_fresh:.1f}"
    print(f"  PASS spore-born faster    spore d={d_child:.1f} "
          f"< fresh d={d_fresh:.1f}")


def test_determinism():
    """Same seed + setup → identical outcome."""
    def run():
        np.random.seed(0)
        mem = _make_mem(energy=0.9)
        mem.directional_bias[:] = [0.0, 0.1, 0.0, 0.5, 0.0]
        sf = SporeField()
        spore = sporulate(mem, sf, mutation_rate=0.05)
        child = spore.germinate()
        return (round(child.directional_bias[3], 6),
                child.generation)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    """Expected methods on all Brick 27 classes."""
    sf = SporeField()
    for m in ("add", "step", "viable_count", "total",
              "ready_to_germinate", "disperse"):
        assert hasattr(sf, m) and callable(getattr(sf, m))
    mem = _make_mem()
    spore = sporulate(mem, sf, mutation_rate=0.0)
    for m in ("mutate", "step", "is_viable", "germinate"):
        assert hasattr(spore, m) and callable(getattr(spore, m))
    for fn in (sporulate, germinate_colony):
        assert callable(fn)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 27 — Spore Dispersal & Serialization Validation")
    print("=" * 72)
    test_sporulate_requires_energy()
    test_sporulate_costs_energy()
    test_spore_carries_parent_bias()
    test_spore_mutation_changes_bias()
    test_spore_viability_decays()
    test_dormant_spore_slow_decay()
    test_spore_germinates_to_mem()
    test_germination_inherits_generation()
    test_germination_inherits_bias()
    test_spore_field_ages_spores()
    test_spore_field_dormancy_from_nutrient()
    test_ready_to_germinate()
    test_dispersal_moves_spores()
    test_spore_born_learns_faster()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Three panels:
    Left:   Parent mycelium with developed bias
    Middle: Dispersed spore on new field
    Right:  Child colony germinated from spore
    """
    fig, axes = plt.subplots(1, 3, figsize=(18, 6))

    # --- Panel 1: parent colony ---
    np.random.seed(7)
    field_parent = _noisy_field(seed=7, source=(70, 70), noise_sigma=2.0)
    parent_mem = _make_mem(x=20, y=20, noise=0.0, energy=0.9)
    for _ in range(150):
        parent_mem.step(field_parent)

    ax = axes[0]
    ax.imshow(field_parent.grid.T, origin="lower",
              extent=[0, 100, 0, 100], cmap="YlGn", alpha=0.4)
    trace = np.array(parent_mem.trace)
    ax.plot(trace[:, 0], trace[:, 1], color="steelblue", lw=1.5,
            alpha=0.7, label="parent path")
    ax.scatter([parent_mem.x], [parent_mem.y], c="darkblue", s=80,
               edgecolors="k", zorder=5)
    ax.set_title(f"Parent colony\n"
                 f"bias[3]={parent_mem.directional_bias[3]:.2f}, "
                 f"gen={parent_mem.generation}")
    ax.set_xlabel("x"); ax.set_ylabel("y"); ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    # --- Panel 2: spore at new location ---
    sf = SporeField()
    spore = sporulate(parent_mem, sf, mutation_rate=0.05,
                      x=20, y=80, dormant=True)

    ax2 = axes[1]
    field_spore = _noisy_field(seed=7, source=(70, 70), noise_sigma=2.0)
    ax2.imshow(field_spore.grid.T, origin="lower",
               extent=[0, 100, 0, 100], cmap="YlGn", alpha=0.4)
    ax2.scatter([spore.x], [spore.y], c="darkorange", s=200,
                marker="o", edgecolors="k", zorder=5,
                label="spore")
    # Arrow to show dispersal from parent position
    ax2.annotate("", xy=(spore.x, spore.y),
                 xytext=(parent_mem.x, parent_mem.y),
                 arrowprops=dict(arrowstyle="->", color="darkorange",
                                  lw=1.5, ls="--"))
    ax2.set_title(f"Spore dispersed\n"
                  f"gen={spore.generation}, "
                  f"viability={spore.viability:.2f}")
    ax2.set_xlabel("x"); ax2.set_ylabel("y"); ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)

    # --- Panel 3: child colony germinated ---
    child_mem = spore.germinate(noise=0.0, initial_energy=0.9)
    field_child = _noisy_field(seed=7, source=(70, 70), noise_sigma=2.0)
    for _ in range(150):
        child_mem.step(field_child)

    ax3 = axes[2]
    ax3.imshow(field_child.grid.T, origin="lower",
               extent=[0, 100, 0, 100], cmap="YlGn", alpha=0.4)
    trace_c = np.array(child_mem.trace)
    ax3.plot(trace_c[:, 0], trace_c[:, 1], color="darkorange", lw=1.5,
             alpha=0.7, label="child path")
    ax3.scatter([child_mem.x], [child_mem.y], c="firebrick", s=80,
                edgecolors="k", zorder=5)
    ax3.set_title(f"Child colony (from spore)\n"
                  f"bias[3]={child_mem.directional_bias[3]:.2f}, "
                  f"gen={child_mem.generation}")
    ax3.set_xlabel("x"); ax3.set_ylabel("y"); ax3.legend(fontsize=8)
    ax3.grid(alpha=0.3)

    plt.suptitle("Brick 27 — Spore Dispersal & Serialization\n"
                 "(learned bias persists across locations)",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
