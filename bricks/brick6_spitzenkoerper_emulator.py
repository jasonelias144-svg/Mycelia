"""
brick6_spitzenkoerper_emulator.py
=================================
Brick 6 of the artificial mycelial network architecture.

Wraps a TransportLayer (Brick 5) with a Spitzenkörper emulator —
short-timescale directional persistence that keeps each hyphal
tip committed to its current growth direction.

Design:
  - Per-agent EMA of recent headings ("momentum heading").
  - The agent's sense_gradient is wrapped: the sensor's preferred
    turn is blended with a pull toward the momentum heading.
      return = raw - s * (intended_heading - momentum_heading)
    The blend form scales the sensor signal by (1-s), which damps
    noise; the correction term gives short-term persistence.
  - Strength s grows with (a) net energy inflow (a tip being fed
    from behind has a reason to keep moving) and (b) stress
    priming (a primed tip commits harder).

Dependency: brick1..brick5.

This completes the six-brick architecture. Composed, they form
a decentralized, self-organizing mycelial network exhibiting
all four of Šekrst's minimal-cognition criteria.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick5_transport_layer import TransportLayer, _build_chain, _agent_by_id


def _angle_diff(a, b):
    """Signed shortest angle from b to a, in (-π, π]."""
    return (a - b + np.pi) % (2 * np.pi) - np.pi


class SpitzenkoerperEmulator:
    """Short-timescale heading persistence, biased by transport inflow
    and stress priming."""

    def __init__(
        self,
        transport: TransportLayer,
        momentum_alpha: float = 0.7,        # EMA weight on old momentum
        base_strength: float = 0.30,        # baseline persistence
        transport_gain: float = 0.25,       # extra strength from inflow
        priming_gain: float = 0.35,         # extra strength from priming
        max_strength: float = 0.80,
        max_correction: float = 0.15,       # cap on the pull-back term
        inflow_normalization: float = 0.05, # inflow above this saturates
    ):
        self.transport = transport
        self.momentum_alpha = momentum_alpha
        self.base_strength = base_strength
        self.transport_gain = transport_gain
        self.priming_gain = priming_gain
        self.max_strength = max_strength
        self.max_correction = max_correction
        self.inflow_normalization = inflow_normalization

        # state
        self.momentum = {}           # agent_id -> heading angle (EMA)
        self._originals = {}         # agent_id -> unwrapped sense_gradient
        self._wrapped_ids = set()
        self._net_inflow = {}        # agent_id -> last computed net inflow
        self.history = [self._snapshot()]

    # --------------------------------------------------------
    # Pass-throughs
    # --------------------------------------------------------
    @property
    def agents(self):        return self.transport.agents
    @property
    def dead_agents(self):   return self.transport.dead_agents
    @property
    def tree(self):          return self.transport.tree
    @property
    def branch_events(self): return self.transport.branch_events
    @property
    def step_count(self):    return self.transport.step_count
    @property
    def total_born(self):    return self.transport.total_born
    @property
    def population_history(self):
        return self.transport.population_history

    # --------------------------------------------------------
    # Public step
    # --------------------------------------------------------
    def step(self, field: NutrientField, dt: float = 1.0):
        self._ensure_wrapped()
        self._update_momenta()
        self._net_inflow = self._compute_net_inflow()
        self.transport.step(field, dt)
        self.history.append(self._snapshot())

    # --------------------------------------------------------
    # Wrapping
    # --------------------------------------------------------
    def _ensure_wrapped(self):
        live_ids = {a.agent_id for a in self.transport.agents}
        self._wrapped_ids &= live_ids
        for k in list(self._originals.keys()):
            if k not in live_ids:
                del self._originals[k]
        for k in list(self.momentum.keys()):
            if k not in live_ids:
                del self.momentum[k]
        for agent in self.transport.agents:
            if agent.agent_id not in self._wrapped_ids:
                # Repair (Claude, 2026-12-25): the transport's agents are
                # Brick 3 StructuralMemory wrappers, and the sensing they
                # use lives on the HyphalAgent inside (Brick 3 installs its
                # biased sensing there). Wrap that one; an agent without an
                # inner .agent is wrapped as before.
                sensor = getattr(agent, "agent", agent)
                orig = sensor.sense_gradient
                self._originals[agent.agent_id] = orig
                sensor.sense_gradient = self._make_wrapper(agent, orig)
                self._wrapped_ids.add(agent.agent_id)

    def _make_wrapper(self, agent, original_sense):
        owner = self
        def wrapped(field):
            return owner._modulated_sense(agent, original_sense, field)
        return wrapped

    # --------------------------------------------------------
    # Core mechanic
    # --------------------------------------------------------
    def _modulated_sense(self, agent, original_sense, field):
        raw = original_sense(field)
        aid = agent.agent_id
        mom = self.momentum.get(aid, agent.heading)
        intended = agent.heading + raw
        deviation = _angle_diff(intended, mom)
        s = self._strength_for(agent)
        correction = -s * deviation
        correction = float(np.clip(correction, -self.max_correction,
                                   self.max_correction))
        return raw + correction

    def _strength_for(self, agent):
        s = self.base_strength
        inflow = self._net_inflow.get(agent.agent_id, 0.0)
        if inflow > 0:
            s += self.transport_gain * min(
                1.0, inflow / self.inflow_normalization)
        s += self.priming_gain * agent.stress_priming
        return min(s, self.max_strength)

    # --------------------------------------------------------
    # State updates
    # --------------------------------------------------------
    def _update_momenta(self):
        for agent in self.transport.agents:
            aid = agent.agent_id
            if aid in self.momentum:
                delta = _angle_diff(agent.heading, self.momentum[aid])
                self.momentum[aid] += (1 - self.momentum_alpha) * delta
            else:
                self.momentum[aid] = agent.heading

    def _compute_net_inflow(self):
        """Predictive snapshot of impending energy flow per agent."""
        live = {a.agent_id: a for a in self.transport.agents}
        net = {aid: 0.0 for aid in live}
        for p, c in self.transport._edges():
            delta = self.transport.diffusion_rate * (
                live[p].regulator.energy - live[c].regulator.energy)
            delta = float(np.clip(delta, -self.transport.max_per_step,
                                  self.transport.max_per_step))
            net[c] += delta
            net[p] -= delta
        return net

    def _snapshot(self):
        devs = []
        for a in self.transport.agents:
            mom = self.momentum.get(a.agent_id, a.heading)
            devs.append(abs(_angle_diff(a.heading, mom)))
        return {
            "step": self.transport.step_count,
            "population": len(self.transport.agents),
            "mean_momentum_deviation": float(np.mean(devs)) if devs else 0.0,
        }


# ============================================================
# Visualization
# ============================================================

def visualize_comparison(field_base, runs, suptitle="Brick 6 — Spitzenkörper"):
    """runs: list of (label, field, mycelium)"""
    n = len(runs)
    fig, axes = plt.subplots(1, n, figsize=(8 * n, 8))
    if n == 1:
        axes = [axes]
    for ax, (label, field, my) in zip(axes, runs):
        ax.imshow(field.grid.T, origin="lower",
                  extent=[0, field.width, 0, field.height],
                  cmap="YlGn", alpha=0.45)
        for a in my.dead_agents:
            t = np.array(a.trace)
            if len(t):
                ax.plot(t[:, 0], t[:, 1], color="gray", lw=0.3, alpha=0.3)
        for a in my.agents:
            t = np.array(a.trace)
            if len(t):
                ax.plot(t[:, 0], t[:, 1], color="steelblue", lw=0.5,
                        alpha=0.6)
        if my.agents:
            ax.scatter([a.x for a in my.agents], [a.y for a in my.agents],
                       c=[a.regulator.energy for a in my.agents],
                       cmap="RdYlGn", vmin=0, vmax=1, s=25,
                       edgecolors="k", linewidths=0.3, zorder=5)
        ax.set_title(f"{label}: {len(my.agents)} live, {my.total_born} born")
        ax.set_xlim(0, field.width)
        ax.set_ylim(0, field.height)
        ax.set_aspect("equal")
    fig.suptitle(suptitle)
    plt.tight_layout()
    plt.show()


# ============================================================
# Validation Tests
# ============================================================

def _single_agent_stack(field, x=50, y=50, heading=0.0,
                        energy=0.9, noise=0.02, branch_prob=0.0):
    agent = HyphalAgent(x, y, heading=heading, speed=0.5, noise=noise,
                        consumption_rate=0.0)
    reg = ViabilityRegulator(agent, initial_energy=energy)
    mem = StructuralMemory(reg)
    mem.agent_id = 0
    my = Mycelium(mem, branch_prob=branch_prob, bias_threshold=float("inf"))
    tr = TransportLayer(my)
    return my, mem, tr


def test_momentum_pulls_heading_back():
    """After a forced turn, momentum should pull the heading back."""
    field = NutrientField(100, 100, initial=1.0)
    my, mem, tr = _single_agent_stack(field, noise=0.0)
    em = SpitzenkoerperEmulator(tr, base_strength=0.5,
                                momentum_alpha=0.7)
    # establish momentum at heading 0
    for _ in range(20):
        em.step(field)
    assert abs(_angle_diff(mem.heading, 0.0)) < 0.01, \
        f"unexpected drift: {mem.heading:.3f}"
    # force a turn
    mem.agent.heading = 0.30
    h_after_force = mem.heading
    # let the emulator pull back (no sensor signal in uniform field)
    for _ in range(10):
        em.step(field)
    h_after = mem.heading
    assert h_after < h_after_force - 0.10, \
        f"did not pull back: {h_after_force:.3f} -> {h_after:.3f}"
    print(f"  PASS pull back after turn  0.300 -> {h_after:.3f}")


def test_no_effect_first_step():
    """First step: no momentum yet, so no correction should apply."""
    field = NutrientField(100, 100, initial=1.0)
    my, mem, tr = _single_agent_stack(field, noise=0.0)
    em = SpitzenkoerperEmulator(tr, base_strength=0.9)
    # manually seed a fake heading (never gone through a step yet)
    mem.agent.heading = 0.5
    orig = lambda f: 0.0
    raw = em._modulated_sense(mem, orig, field)
    # momentum not in dict, so mom = heading = 0.5, deviation = 0
    assert abs(raw) < 1e-9, f"first-step correction not zero: {raw}"
    print(f"  PASS no first-step effect  raw={raw:.6f}")


def test_max_correction_cap():
    """Huge deviation must be clipped to max_correction."""
    field = NutrientField(100, 100, initial=1.0)
    my, mem, tr = _single_agent_stack(field, noise=0.0)
    em = SpitzenkoerperEmulator(tr, base_strength=1.0, max_correction=0.15)
    em.momentum[0] = 0.0
    mem.agent.heading = 1.0
    orig = lambda f: 0.0
    raw = em._modulated_sense(mem, orig, field)
    assert abs(raw) <= 0.15 + 1e-9, f"correction exceeded cap: {raw:.3f}"
    print(f"  PASS max correction cap    |corr|={abs(raw):.3f}")


def test_inflow_boosts_strength():
    """A fed child has higher effective strength than its donor parent."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.1])
    tr = TransportLayer(my)
    em = SpitzenkoerperEmulator(tr, transport_gain=0.5,
                                inflow_normalization=0.05)
    em._net_inflow = em._compute_net_inflow()
    s_parent = em._strength_for(mems[0])
    s_child = em._strength_for(mems[1])
    assert s_child > s_parent + 0.1, \
        f"inflow not boosting: parent {s_parent:.3f}, child {s_child:.3f}"
    print(f"  PASS inflow boosts         parent={s_parent:.3f} "
          f"child={s_child:.3f}")


def test_priming_boosts_strength():
    """Primed agents have higher effective strength."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.5])
    tr = TransportLayer(my)
    em = SpitzenkoerperEmulator(tr, priming_gain=0.5)
    mems[0].stress_priming = 0.0
    s0 = em._strength_for(mems[0])
    mems[0].stress_priming = 1.0
    s1 = em._strength_for(mems[0])
    assert s1 > s0 + 0.4, f"priming not boosting: {s0:.3f} -> {s1:.3f}"
    print(f"  PASS priming boosts        {s0:.2f} -> {s1:.2f}")


def test_noisy_field_straighter_path():
    """In a purely noisy field, emulator produces straighter paths."""
    def run(with_em, seed):
        np.random.seed(seed)
        field = NutrientField(100, 100, initial=0.5)
        rng = np.random.RandomState(seed + 100)
        field.grid += rng.normal(0, 3.0, field.grid.shape)
        field.grid = np.clip(field.grid, 0.0, None)

        agent = HyphalAgent(50, 50, heading=0.0, speed=0.5, noise=0.02,
                            consumption_rate=0.0)
        reg = ViabilityRegulator(agent, initial_energy=0.95)
        mem = StructuralMemory(reg)
        mem.agent_id = 0
        my = Mycelium(mem, branch_prob=0.0, bias_threshold=float("inf"))
        tr = TransportLayer(my)
        stepper = (SpitzenkoerperEmulator(tr, base_strength=0.5,
                                          momentum_alpha=0.7)
                   if with_em else tr)
        for _ in range(150):
            stepper.step(field)
        path = np.array(mem.trace)
        if len(path) < 2:
            return 0.0
        seg = np.sqrt(np.diff(path[:, 0])**2 + np.diff(path[:, 1])**2)
        L = seg.sum()
        if L < 1e-6:
            return 0.0
        D = np.hypot(path[-1, 0] - path[0, 0], path[-1, 1] - path[0, 1])
        return D / L

    seeds = [0, 1, 2, 3, 4]
    eff_base = np.mean([run(False, s) for s in seeds])
    eff_em = np.mean([run(True, s) for s in seeds])
    assert eff_em > eff_base * 1.15, \
        f"emulator did not straighten: base={eff_base:.3f}, em={eff_em:.3f}"
    print(f"  PASS straighter path       base={eff_base:.3f} "
          f"em={eff_em:.3f}  (+{100 * (eff_em / eff_base - 1):.0f}%)")


def test_still_turns_toward_gradient():
    """Emulator must not prevent chemotaxis in a real gradient."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    agent = HyphalAgent(20, 50, heading=0.0, noise=0.02, speed=0.5,
                        consumption_rate=0.0)
    reg = ViabilityRegulator(agent, initial_energy=0.9)
    mem = StructuralMemory(reg)
    mem.agent_id = 0
    my = Mycelium(mem, branch_prob=0.0, bias_threshold=float("inf"))
    tr = TransportLayer(my)
    em = SpitzenkoerperEmulator(tr, base_strength=0.3)
    for _ in range(200):
        em.step(field)
    assert mem.x > 40, f"failed to climb with emulator: x={mem.x:.1f}"
    print(f"  PASS still chemotaxes      final=({mem.x:.1f}, {mem.y:.1f})")


def test_full_stack_still_rescues():
    """Bricks 1–6 still rescue a starving child via transport."""
    def run(with_em):
        field = NutrientField(100, 100, initial=0.0)
        field.add_gaussian(20, 50, amplitude=20.0, sigma=8.0)
        my, mems = _build_chain(field, [0.9, 0.1],
                                positions=[(20, 50), (80, 50)])
        tr = TransportLayer(my, diffusion_rate=0.2, loss=0.02,
                            enable_stress_signal=False)
        stepper = (SpitzenkoerperEmulator(tr, base_strength=0.3)
                   if with_em else tr)
        for _ in range(300):
            stepper.step(field)
            if _agent_by_id(my, 1).dead:
                break
        child = _agent_by_id(my, 1)
        return child.regulator.energy, child.regulator.integrity

    e, i = run(with_em=True)
    assert i > 0.9, f"emulator broke rescue: I={i:.3f}, E={e:.3f}"
    print(f"  PASS full stack rescue    child E={e:.2f} I={i:.2f}")


def run_all_tests():
    print("=" * 68)
    print(" Brick 6 — Spitzenkörper Emulator Validation")
    print("=" * 68)
    test_momentum_pulls_heading_back()
    test_no_effect_first_step()
    test_max_correction_cap()
    test_inflow_boosts_strength()
    test_priming_boosts_strength()
    test_noisy_field_straighter_path()
    test_still_turns_toward_gradient()
    test_full_stack_still_rescues()
    print("=" * 68)
    print(" All tests passed.")
    print("=" * 68)


# ============================================================
# Demo
# ============================================================

def demo():
    """Same environment, same seed, same colony — one run without
    the emulator and one with. The emulated run should show
    straighter hyphal tracks and faster target acquisition."""
    import copy
    np.random.seed(42)
    base = NutrientField(100, 100, initial=0.0)
    base.add_gaussian(70, 70, amplitude=25.0, sigma=14.0)
    base.add_gaussian(35, 45, amplitude=6.0, sigma=6.0)
    rng = np.random.RandomState(1)
    base.grid += np.clip(rng.normal(0, 1.5, base.grid.shape), None, None)
    base.grid = np.clip(base.grid, 0.0, None)

    runs = []
    for label, with_em in [("without Spitzenkörper", False),
                           ("with Spitzenkörper", True)]:
        field = copy.deepcopy(base)
        np.random.seed(7)
        agent = HyphalAgent(10, 10, heading=0.7, speed=0.5, noise=0.08,
                            consumption_rate=0.004)
        reg = ViabilityRegulator(agent, initial_energy=0.75)
        mem = StructuralMemory(reg)
        my = Mycelium(mem, branch_prob=0.05, bias_threshold=0.25,
                      max_population=200)
        tr = TransportLayer(my, diffusion_rate=0.20, loss=0.02)
        stepper = (SpitzenkoerperEmulator(tr, base_strength=0.4,
                                          momentum_alpha=0.7)
                   if with_em else tr)
        for _ in range(500):
            stepper.step(field)
        runs.append((label, field, my))

    visualize_comparison(
        base, runs,
        suptitle="Brick 6 — Spitzenkörper on vs off (same field, same seed)")


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
