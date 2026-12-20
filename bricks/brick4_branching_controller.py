"""
brick4_branching_controller.py
==============================
Brick 4 of the artificial mycelial network architecture.

Promotes a single StructuralMemory agent (Brick 3) into a
population — a mycelium — via a branching rule:

    branch iff  regulator.surplus is True
            AND max(directional_bias[non_straight]) > bias_threshold
            AND rand() < branch_prob

The child inherits the parent's directional_bias (plus mutation),
gets a small boost in the branch direction, inherits a fraction
of the parent's stress_priming (transgenerational memory), and
starts with `child_initial_energy`. The parent pays
`parent_energy_cost` from its own reserves.

Dependency: brick1_hyphal_agent.py, brick2_viability_regulator.py,
            brick3_structural_memory.py.

Interface hooks for future bricks:
  [BRICK 5] transport layer can flow along `tree` (parent/child links)
  [BRICK 6] Spitzenkörper persistence can bias `bias_boost_on_branch`
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory


# ============================================================
# Brick 4: Mycelium (population + branching)
# ============================================================

class Mycelium:
    """Population of StructuralMemory agents with lateral branching."""

    def __init__(
        self,
        initial_mem: StructuralMemory,
        max_population: int = 200,
        # branch trigger
        branch_prob: float = 0.05,
        bias_threshold: float = 0.3,
        allow_straight: bool = False,
        # costs / inheritance
        parent_energy_cost: float = 0.30,
        child_initial_energy: float = 0.30,
        child_initial_integrity: float = 1.0,
        bias_mutation_std: float = 0.10,
        bias_boost_on_branch: float = 0.10,
        priming_inheritance: float = 0.5,
    ):
        self.agents = [initial_mem]
        self.dead_agents = []
        self.max_population = max_population

        self.branch_prob = branch_prob
        self.bias_threshold = bias_threshold
        self.allow_straight = allow_straight
        self.parent_energy_cost = parent_energy_cost
        self.child_initial_energy = child_initial_energy
        self.child_initial_integrity = child_initial_integrity
        self.bias_mutation_std = bias_mutation_std
        self.bias_boost_on_branch = bias_boost_on_branch
        self.priming_inheritance = priming_inheritance

        # bookkeeping
        self.next_id = 1
        initial_mem.agent_id = 0
        initial_mem.parent_id = None
        initial_mem.generation = 0
        self.tree = {0: None}
        self.branch_events = []          # (parent_id, child_id, step)
        self.step_count = 0
        self.population_history = [1]

    # --------------------------------------------------------
    # Stepping
    # --------------------------------------------------------
    def step(self, field: NutrientField, dt: float = 1.0):
        self.step_count += 1
        for a in list(self.agents):
            a.step(field, dt)
            if a.dead:
                self.agents.remove(a)
                self.dead_agents.append(a)
                continue
            if (self._should_branch(a)
                    and len(self.agents) < self.max_population):
                child = self._branch(a)
                self.agents.append(child)
        self.population_history.append(len(self.agents))

    # --------------------------------------------------------
    # Branch decision
    # --------------------------------------------------------
    def _should_branch(self, agent: StructuralMemory) -> bool:
        if not agent.regulator.surplus:
            return False
        best_slot = int(np.argmax(agent.directional_bias))
        if agent.directional_bias[best_slot] < self.bias_threshold:
            return False
        if not self.allow_straight:
            zero_slot = int(np.argmin(np.abs(agent.sensor_angles)))
            if best_slot == zero_slot:
                return False
        return np.random.rand() < self.branch_prob

    # --------------------------------------------------------
    # Branch execution
    # --------------------------------------------------------
    def _branch(self, parent: StructuralMemory) -> StructuralMemory:
        # 1. determine branch direction from parent's bias
        best_slot = int(np.argmax(parent.directional_bias))
        branch_angle = float(parent.sensor_angles[best_slot])
        child_heading = parent.heading + branch_angle

        # 2. build fresh child (Brick 1 ← 2 ← 3 stack)
        child_agent = HyphalAgent(
            x=parent.x, y=parent.y,
            heading=child_heading,
            speed=parent.regulator._base["speed"],
            sensor_distance=parent.agent.sensor_distance,
            sensor_angles=parent.agent.sensor_angles,
            turn_rate=parent.regulator._base["turn_rate"],
            noise=parent.regulator._base["noise"],
            consumption_rate=parent.agent.consumption_rate,
        )
        child_reg = ViabilityRegulator(
            child_agent,
            initial_energy=self.child_initial_energy,
            initial_integrity=self.child_initial_integrity,
        )
        child_mem = StructuralMemory(
            child_reg,
            bias_gain=parent.bias_gain,
            bias_max=parent.bias_max,
            bias_decay=parent.bias_decay,
            delta_threshold=parent.delta_threshold,
            priming_gain=parent.priming_gain,
            priming_decay=parent.priming_decay,
            priming_band_shift=parent.priming_band_shift,
            priming_critical_shift=parent.priming_critical_shift,
        )

        # 3. inherit directional bias (in-place, so biased sensing sees it)
        noise = np.random.normal(
            0.0, self.bias_mutation_std,
            size=child_mem.directional_bias.shape)
        child_mem.directional_bias[:] = parent.directional_bias + noise
        child_mem.directional_bias[best_slot] += self.bias_boost_on_branch

        # 4. inherit a fraction of stress priming (transgenerational memory)
        child_mem.stress_priming = (
            parent.stress_priming * self.priming_inheritance)

        # 5. bookkeeping
        child_mem.agent_id = self.next_id
        child_mem.parent_id = parent.agent_id
        child_mem.generation = parent.generation + 1
        self.tree[child_mem.agent_id] = parent.agent_id
        self.branch_events.append(
            (parent.agent_id, child_mem.agent_id, self.step_count))
        self.next_id += 1

        # 6. parent pays the cost (energy clamped to non-negative)
        parent.regulator.energy = max(
            0.0, parent.regulator.energy - self.parent_energy_cost)

        return child_mem

    # --------------------------------------------------------
    # Convenience
    # --------------------------------------------------------
    @property
    def generation_of(self):
        return {a.agent_id: a.generation
                for a in self.agents + self.dead_agents}

    @property
    def total_born(self):
        return len(self.tree)


# ============================================================
# Visualization
# ============================================================

def visualize_network(field, mycelium, title="Mycelial Network"):
    fig = plt.figure(figsize=(12, 10))
    gs = GridSpec(2, 1, height_ratios=[3, 1], hspace=0.25)

    # --- top: field + all traces ---
    ax = fig.add_subplot(gs[0])
    im = ax.imshow(field.grid.T, origin="lower",
                   extent=[0, field.width, 0, field.height], cmap="YlGn")
    plt.colorbar(im, ax=ax, label="Nutrient")

    # dead agents (ghost skeleton)
    for a in mycelium.dead_agents:
        t = np.array(a.trace)
        if len(t):
            ax.plot(t[:, 0], t[:, 1], color="gray", lw=0.3, alpha=0.4)
            ax.plot(a.x, a.y, "x", color="gray", ms=4, mew=0.5)

    # live agents (colored by generation)
    gen_of = mycelium.generation_of
    gens = [gen_of[a.agent_id] for a in mycelium.agents] or [0]
    vmax = max(gens) if gens else 1
    cmap = plt.cm.viridis
    for a in mycelium.agents:
        t = np.array(a.trace)
        if len(t):
            ax.plot(t[:, 0], t[:, 1], color=cmap(gen_of[a.agent_id] / max(vmax, 1)),
                    lw=0.7, alpha=0.75)
    if mycelium.agents:
        xs = [a.x for a in mycelium.agents]
        ys = [a.y for a in mycelium.agents]
        cs = [gen_of[a.agent_id] for a in mycelium.agents]
        sc = ax.scatter(xs, ys, c=cs, cmap="viridis", s=18,
                        edgecolors="k", linewidths=0.4, zorder=5)
        plt.colorbar(sc, ax=ax, label="generation", shrink=0.7)

    # branch events (children's starting positions)
    if mycelium.branch_events:
        child_ids = {cid for (_, cid, _) in mycelium.branch_events}
        bx, by = [], []
        for a in mycelium.agents + mycelium.dead_agents:
            if a.agent_id in child_ids and len(a.trace):
                bx.append(a.trace[0][0]); by.append(a.trace[0][1])
        ax.scatter(bx, by, marker="*", s=70, color="orange",
                   edgecolors="k", linewidths=0.5, zorder=6,
                   label=f"branches ({len(bx)})")
        ax.legend(loc="upper left")

    ax.set_title(title); ax.set_xlabel("x"); ax.set_ylabel("y")

    # --- bottom: population over time ---
    ax2 = fig.add_subplot(gs[1])
    ax2.plot(mycelium.population_history, color="darkgreen")
    ax2.set_xlabel("step"); ax2.set_ylabel("live agents")
    ax2.set_title(f"Final: {len(mycelium.agents)} live, "
                  f"{len(mycelium.dead_agents)} dead, "
                  f"{mycelium.total_born} ever born")

    plt.tight_layout(); plt.show()


# ============================================================
# Validation Tests
# ============================================================

def _make_agent(field, x=None, y=None, heading=0.0, initial_energy=0.95,
                consumption_rate=0.005):
    if x is None: x = field.width / 2
    if y is None: y = field.height / 2
    agent = HyphalAgent(x, y, heading=heading, speed=0.5, noise=0.02,
                        consumption_rate=consumption_rate)
    reg = ViabilityRegulator(agent, initial_energy=initial_energy)
    return StructuralMemory(reg)


def test_no_branch_without_bias():
    """Surplus + no directional bias → no branching."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=1.0)   # uniform: bias stays ~0
    mem = _make_agent(field)
    my = Mycelium(mem, branch_prob=0.5)            # generous prob
    for _ in range(120):
        my.step(field)
    assert len(my.agents) == 1, f"branched without bias: {len(my.agents)}"
    print(f"  PASS no bias no branch    pop={len(my.agents)}")


def test_no_branch_without_surplus():
    """High bias + low energy → no branching (surplus is required)."""
    np.random.seed(1)
    field = NutrientField(100, 100, initial=0.0)   # barren
    mem = _make_agent(field, initial_energy=0.5)
    mem.directional_bias[4] = 1.0                  # strong +pi/2 bias
    my = Mycelium(mem, branch_prob=0.99)
    for _ in range(20):
        my.step(field)
        assert len(my.agents) == 1
    print(f"  PASS no surplus no branch pop={len(my.agents)}")


def test_no_branch_straight():
    """Strong bias on the straight-ahead slot is elongation, not branching."""
    np.random.seed(2)
    field = NutrientField(100, 100, initial=1.0)
    mem = _make_agent(field)
    zero_slot = int(np.argmin(np.abs(mem.sensor_angles)))
    mem.directional_bias[zero_slot] = 1.0
    mem.regulator.surplus = True                   # force trigger conditions
    my = Mycelium(mem, branch_prob=1.0, allow_straight=False)
    for _ in range(50):
        assert not my._should_branch(mem)
    print("  PASS straight no branch")


def test_branch_probability():
    """With all conditions met, branch count ≈ branch_prob × trials."""
    np.random.seed(3)
    field = NutrientField(100, 100, initial=1.0)
    mem = _make_agent(field)
    mem.regulator.surplus = True
    mem.directional_bias[4] = 1.0
    my = Mycelium(mem, branch_prob=0.05)
    n = 2000
    hits = sum(my._should_branch(mem) for _ in range(n))
    ratio = hits / n
    assert 0.03 < ratio < 0.07, f"branch ratio {ratio:.3f} outside [0.03, 0.07]"
    print(f"  PASS branch probability   ratio={ratio:.3f} (target 0.05)")


def test_parent_pays_cost():
    """A branch must cost the parent parent_energy_cost."""
    np.random.seed(4)
    field = NutrientField(100, 100, initial=1.0)
    mem = _make_agent(field)
    mem.regulator.energy = 0.90
    mem.regulator.surplus = True
    mem.directional_bias[4] = 1.0
    my = Mycelium(mem, parent_energy_cost=0.30, child_initial_energy=0.30)
    e_before = mem.regulator.energy
    my._branch(mem)
    e_after = mem.regulator.energy
    assert abs((e_before - e_after) - 0.30) < 1e-9, \
        f"parent cost {e_before - e_after:.3f} != 0.30"
    print(f"  PASS parent pays cost     0.90 -> {e_after:.2f}")


def test_child_inherits_bias():
    """Child bias ≈ parent bias + small noise + boost on branch slot."""
    np.random.seed(5)
    field = NutrientField(100, 100, initial=1.0)
    mem = _make_agent(field)
    mem.regulator.energy = 0.90
    mem.regulator.surplus = True
    mem.directional_bias[:] = [0.0, 0.1, 0.0, 0.6, 0.2]
    my = Mycelium(mem, bias_mutation_std=0.0,
                  bias_boost_on_branch=0.10)
    child = my._branch(mem)
    expected = np.array([0.0, 0.1, 0.0, 0.6, 0.2])
    expected[3] += 0.10
    assert np.allclose(child.directional_bias, expected), \
        f"bias mismatch: {child.directional_bias}"
    print(f"  PASS bias inheritance     child bias={np.round(child.directional_bias, 2)}")


def test_child_heading_biased():
    """Child heading = parent heading + dominant-bias sensor angle."""
    np.random.seed(6)
    field = NutrientField(100, 100, initial=1.0)
    mem = _make_agent(field, heading=0.0)
    mem.regulator.energy = 0.90
    mem.regulator.surplus = True
    mem.directional_bias[:] = [0.0, 0.0, 0.0, 1.0, 0.0]   # +pi/4 slot
    my = Mycelium(mem, bias_mutation_std=0.0)
    child = my._branch(mem)
    expected = mem.heading + float(mem.sensor_angles[3])
    assert abs(child.heading - expected) < 1e-9, \
        f"child heading {child.heading:.3f} != {expected:.3f}"
    print(f"  PASS child heading        {child.heading:.3f} "
          f"(= parent 0.0 + slot {mem.sensor_angles[3]:.3f})")


def test_transgenerational_priming():
    """Child inherits parent priming × priming_inheritance."""
    np.random.seed(7)
    field = NutrientField(100, 100, initial=1.0)
    mem = _make_agent(field)
    mem.regulator.energy = 0.90
    mem.regulator.surplus = True
    mem.directional_bias[4] = 1.0
    mem.stress_priming = 0.80
    my = Mycelium(mem, priming_inheritance=0.5)
    child = my._branch(mem)
    assert abs(child.stress_priming - 0.40) < 1e-9, \
        f"priming {child.stress_priming:.3f} != 0.40"
    print(f"  PASS transgenerational    parent 0.80 -> child "
          f"{child.stress_priming:.2f}")


def test_population_grows_in_rich_field():
    """In a rich field one agent becomes many."""
    np.random.seed(8)
    field = NutrientField(100, 100, initial=0.0)
    # dense scattered nutrients
    rng = np.random.RandomState(8)
    for _ in range(30):
        field.add_gaussian(rng.uniform(10, 90), rng.uniform(10, 90),
                           amplitude=5.0, sigma=6.0)
    mem = _make_agent(field, x=50, y=50, heading=0.3)
    my = Mycelium(mem, branch_prob=0.10)
    for _ in range(200):
        my.step(field)
    assert len(my.agents) > 3, f"no growth: pop={len(my.agents)}"
    print(f"  PASS rich field growth    pop={len(my.agents)} "
          f"(born {my.total_born})")


def test_population_stable_in_poor_field():
    """In a barren field the population cannot grow and shrinks."""
    np.random.seed(9)
    field = NutrientField(100, 100, initial=0.0)
    mem = _make_agent(field, initial_energy=0.95)
    my = Mycelium(mem, branch_prob=0.5)
    for _ in range(300):
        my.step(field)
    assert len(my.agents) <= 1 and my.total_born <= 1, \
        f"unexpected growth: pop={len(my.agents)}, born={my.total_born}"
    print(f"  PASS poor field stable    pop={len(my.agents)} "
          f"born={my.total_born}")


def test_max_population_cap():
    """Population never exceeds max_population."""
    np.random.seed(10)
    field = NutrientField(100, 100, initial=1.0)   # uniform: no bias, but
    # force bias to trigger branching
    mem = _make_agent(field, initial_energy=0.95)
    my = Mycelium(mem, max_population=3, branch_prob=1.0,
                  bias_threshold=0.0, allow_straight=True)
    for _ in range(50):
        for a in my.agents:
            a.directional_bias[4] = 1.0
            a.regulator.surplus = True
        my.step(field)
    assert len(my.agents) <= 3, f"exceeded cap: {len(my.agents)}"
    print(f"  PASS population cap       pop={len(my.agents)} (cap 3)")


def test_full_stack_still_chemotaxes():
    """Bricks 1+2+3+4 stack still climbs a clean gradient."""
    np.random.seed(11)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    agent = HyphalAgent(20, 50, heading=0.0, noise=0.02, speed=0.5,
                        consumption_rate=0.0)
    reg = ViabilityRegulator(agent, initial_energy=0.9)
    mem = StructuralMemory(reg)
    my = Mycelium(mem, branch_prob=0.0)   # disable branch to isolate chemotaxis
    for _ in range(200):
        my.step(field)
    assert mem.x > 40, f"failed to climb: x={mem.x:.1f}"
    print(f"  PASS chemotaxis intact    final=({mem.x:.1f}, {mem.y:.1f})")


def run_all_tests():
    print("=" * 64)
    print(" Brick 4 — Branching Controller Validation")
    print("=" * 64)
    test_no_branch_without_bias()
    test_no_branch_without_surplus()
    test_no_branch_straight()
    test_branch_probability()
    test_parent_pays_cost()
    test_child_inherits_bias()
    test_child_heading_biased()
    test_transgenerational_priming()
    test_population_grows_in_rich_field()
    test_population_stable_in_poor_field()
    test_max_population_cap()
    test_full_stack_still_chemotaxes()
    print("=" * 64)
    print(" All tests passed.")
    print("=" * 64)


# ============================================================
# Demo
# ============================================================

def demo():
    """One hypha grows toward a nutrient patch; branches spread
    through the patch, deplete it, and partially die back."""
    np.random.seed(42)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(70, 70, amplitude=25.0, sigma=14.0)
    field.add_gaussian(35, 45, amplitude=6.0, sigma=6.0)
    rng = np.random.RandomState(1)
    field.grid += np.clip(rng.normal(0, 0.4, field.grid.shape), None, None)
    field.grid = np.clip(field.grid, 0.0, None)

    agent = HyphalAgent(10, 10, heading=0.7, speed=0.5, noise=0.08,
                        consumption_rate=0.004)
    reg = ViabilityRegulator(agent, initial_energy=0.75,
                             initial_integrity=1.0)
    mem = StructuralMemory(reg)
    my = Mycelium(mem, branch_prob=0.04, bias_threshold=0.25,
                  max_population=200)

    for _ in range(450):
        my.step(field)

    title = (f"Brick 4 — mycelial network  "
             f"({len(my.agents)} live, {my.total_born} ever born)")
    visualize_network(field, my, title=title)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
