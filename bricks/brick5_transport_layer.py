"""
brick5_transport_layer.py
=========================
Brick 5 of the artificial mycelial network architecture.

Wraps a Mycelium (Brick 4) with a transport layer over its
parent-child tree — the analogue of cytoplasmic streaming.

Mechanisms:
  (1) Energy diffusion along each live edge, bidirectional,
      proportional to the local energy gap, with per-edge cap
      and receiver-side loss.
  (2) Stress signalling: distressed endpoints raise their
      neighbour's stress_priming (Brick 3's own mechanism).

Both are purely local: no agent ever sees more than its own
neighbours across the graph.

Dependency: brick1_hyphal_agent.py, brick2_viability_regulator.py,
            brick3_structural_memory.py, brick4_branching_controller.py.

Interface hooks for future bricks:
  [BRICK 6] net flow direction per agent can bias `directional_bias`
            (a hypha that has been fed from behind has a reason to
            keep moving forward)
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium


# ============================================================
# Brick 5: Transport Layer
# ============================================================

class TransportLayer:
    """Resource + signal transport over a Mycelium's tree."""

    def __init__(
        self,
        mycelium: Mycelium,
        # energy diffusion
        diffusion_rate: float = 0.20,
        loss: float = 0.02,
        max_per_step: float = 0.30,
        # stress signalling
        enable_stress_signal: bool = True,
        stress_signal_threshold: float = 0.20,
        stress_signal_gain: float = 0.05,
        stress_signal_decay: float = 0.99,
    ):
        self.mycelium = mycelium
        self.diffusion_rate = diffusion_rate
        self.loss = loss
        self.max_per_step = max_per_step

        self.enable_stress_signal = enable_stress_signal
        self.stress_signal_threshold = stress_signal_threshold
        self.stress_signal_gain = stress_signal_gain
        self.stress_signal_decay = stress_signal_decay

        self.history = [self._snapshot()]

    # --------------------------------------------------------
    # Pass-throughs (so downstream code can treat this like the mycelium)
    # --------------------------------------------------------
    @property
    def agents(self):        return self.mycelium.agents
    @property
    def dead_agents(self):   return self.mycelium.dead_agents
    @property
    def tree(self):          return self.mycelium.tree
    @property
    def branch_events(self): return self.mycelium.branch_events
    @property
    def step_count(self):    return self.mycelium.step_count
    @property
    def total_born(self):    return self.mycelium.total_born
    @property
    def population_history(self):
        return self.mycelium.population_history

    # --------------------------------------------------------
    # Public step
    # --------------------------------------------------------
    def step(self, field: NutrientField, dt: float = 1.0):
        self.mycelium.step(field, dt)
        self._transport_energy()
        if self.enable_stress_signal:
            self._signal_stress()
        self.history.append(self._snapshot())

    # --------------------------------------------------------
    # Helpers
    # --------------------------------------------------------
    def _live_map(self):
        return {a.agent_id: a for a in self.mycelium.agents}

    def _edges(self):
        """Yield (parent_id, child_id) for edges with both ends live."""
        live = {a.agent_id for a in self.mycelium.agents}
        for child_id, parent_id in self.mycelium.tree.items():
            if parent_id is None:
                continue
            if child_id in live and parent_id in live:
                yield (parent_id, child_id)

    # --------------------------------------------------------
    # Energy diffusion
    # --------------------------------------------------------
    def _transport_energy(self):
        live = self._live_map()
        if len(live) < 2:
            return

        # Snapshot energies at start of step
        E_old = {aid: a.regulator.energy for aid, a in live.items()}

        # Tentative transfers, positive = parent -> child
        transfers = []
        for p, c in self._edges():
            delta = self.diffusion_rate * (E_old[p] - E_old[c])
            delta = float(np.clip(delta, -self.max_per_step, self.max_per_step))
            if delta != 0.0:
                transfers.append((p, c, delta))

        if not transfers:
            return

        # Cap per-agent outflow so no donor sends more than it has
        outflow = {}
        for p, c, delta in transfers:
            if delta > 0:
                outflow[p] = outflow.get(p, 0.0) + delta
            elif delta < 0:
                outflow[c] = outflow.get(c, 0.0) + (-delta)
        scale = {aid: (E_old[aid] / out if out > E_old[aid] else 1.0)
                 for aid, out in outflow.items()}

        # Apply
        for p, c, delta in transfers:
            if delta > 0:
                s = scale.get(p, 1.0)
                sent = delta * s
                received = sent * (1.0 - self.loss)
                live[p].regulator.energy -= sent
                live[c].regulator.energy += received
            else:
                s = scale.get(c, 1.0)
                sent = (-delta) * s
                received = sent * (1.0 - self.loss)
                live[c].regulator.energy -= sent
                live[p].regulator.energy += received

        # Clamp
        for a in live.values():
            a.regulator.energy = float(np.clip(a.regulator.energy, 0.0, 1.0))

    # --------------------------------------------------------
    # Stress signalling
    # --------------------------------------------------------
    def _signal_stress(self):
        live = self._live_map()
        if len(live) < 2:
            return

        stressed = {aid for aid, a in live.items()
                    if a.regulator.energy < self.stress_signal_threshold}

        if stressed:
            for p, c in self._edges():
                p_stressed, c_stressed = p in stressed, c in stressed
                if p_stressed and not c_stressed:
                    live[c].stress_priming = min(
                        1.0,
                        live[c].stress_priming + self.stress_signal_gain)
                elif c_stressed and not p_stressed:
                    live[p].stress_priming = min(
                        1.0,
                        live[p].stress_priming + self.stress_signal_gain)

        # Signals fade unless continually renewed
        for a in live.values():
            a.stress_priming *= self.stress_signal_decay

    # --------------------------------------------------------
    # Snapshot
    # --------------------------------------------------------
    def _snapshot(self):
        agents = self.mycelium.agents
        total_e = float(sum(a.regulator.energy for a in agents))
        return {
            "step": self.mycelium.step_count,
            "population": len(agents),
            "total_energy": total_e,
            "mean_energy": total_e / max(1, len(agents)),
        }


# ============================================================
# Visualization
# ============================================================

def visualize(field, transport, title="Mycelial Network (with transport)"):
    my = transport.mycelium
    fig = plt.figure(figsize=(12, 10))
    gs = GridSpec(2, 1, height_ratios=[3, 1], hspace=0.25)

    ax = fig.add_subplot(gs[0])
    im = ax.imshow(field.grid.T, origin="lower",
                   extent=[0, field.width, 0, field.height], cmap="YlGn")
    plt.colorbar(im, ax=ax, label="Nutrient")

    for a in my.dead_agents:
        t = np.array(a.trace)
        if len(t):
            ax.plot(t[:, 0], t[:, 1], color="gray", lw=0.3, alpha=0.35)
    for a in my.agents:
        t = np.array(a.trace)
        if len(t):
            ax.plot(t[:, 0], t[:, 1], color="steelblue", lw=0.5, alpha=0.5)

    if my.agents:
        xs = [a.x for a in my.agents]
        ys = [a.y for a in my.agents]
        es = [a.regulator.energy for a in my.agents]
        sc = ax.scatter(xs, ys, c=es, cmap="RdYlGn", vmin=0, vmax=1,
                        s=30, edgecolors="k", linewidths=0.4, zorder=5)
        plt.colorbar(sc, ax=ax, label="energy", shrink=0.7)
    ax.set_title(title); ax.set_xlabel("x"); ax.set_ylabel("y")

    ax2 = fig.add_subplot(gs[1])
    hist = transport.history
    steps = np.arange(len(hist))
    ax2.plot(steps, [h["total_energy"] for h in hist],
             color="darkgreen", label="colony total energy")
    ax2.plot(steps, [h["population"] for h in hist],
             color="navy", label="population")
    ax2.set_xlabel("step"); ax2.set_ylabel("value")
    ax2.legend(loc="upper right")
    ax2.set_title(
        f"Final: pop={len(my.agents)}  "
        f"E_total={hist[-1]['total_energy']:.2f}  "
        f"born={my.total_born}")
    plt.tight_layout(); plt.show()


# ============================================================
# Test helpers
# ============================================================

def _build_chain(field, energies, positions=None):
    """Build a chain of agents 0-1-2-... with given energies.

    All agents are immobile (speed=0) so transport effects are
    not confounded by movement.
    """
    n = len(energies)
    if positions is None:
        positions = [(20 + 15 * i, 50) for i in range(n)]

    mems = []
    for i, (e, (x, y)) in enumerate(zip(energies, positions)):
        ag = HyphalAgent(x, y, heading=0.0, speed=0.0, noise=0.0,
                        consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=e,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else i - 1
        mem.generation = i
        mems.append(mem)

    my = Mycelium(mems[0], branch_prob=0.0)
    # Repair (Claude, 2026-12-25): a copy, so that removing an agent from
    # the colony (as test_dead_agent_breaks_chain does) leaves the test's
    # own list of agents whole.
    my.agents = list(mems)
    my.tree = {0: None}
    for i in range(1, n):
        my.tree[i] = i - 1
    my.next_id = n
    my.population_history = [n]
    return my, mems


def _agent_by_id(my, aid):
    for a in my.agents + my.dead_agents:
        if a.agent_id == aid:
            return a
    return None


# ============================================================
# Validation Tests
# ============================================================

def test_no_edges_no_flow():
    """A singleton with no edges has no transports."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.5])
    tr = TransportLayer(my)
    e0 = mems[0].regulator.energy
    tr._transport_energy()
    assert abs(mems[0].regulator.energy - e0) < 1e-9
    print(f"  PASS no edges no flow     E={mems[0].regulator.energy:.3f}")


def test_no_flow_equal_energies():
    """Equal energies across an edge -> no transfer."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.5, 0.5])
    tr = TransportLayer(my)
    tr._transport_energy()
    for m in mems:
        assert abs(m.regulator.energy - 0.5) < 1e-9
    print("  PASS no flow equal energies")


def test_flow_follows_gradient():
    """A(0.9) - B(0.1): energy flows A -> B."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.1])
    tr = TransportLayer(my, diffusion_rate=0.2, loss=0.0)
    tr._transport_energy()
    a, b = mems[0].regulator.energy, mems[1].regulator.energy
    assert a < 0.9 and b > 0.1, f"wrong direction: A={a:.3f}, B={b:.3f}"
    assert abs((0.9 - a) - (b - 0.1)) < 1e-9, "transfer not symmetric"
    print(f"  PASS flow follows gradient A={a:.2f}, B={b:.2f}")


def test_flow_both_directions():
    """A(0.9) - B(0.5) - C(0.1): A feeds B; B feeds C."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.5, 0.1])
    tr = TransportLayer(my, diffusion_rate=0.2, loss=0.0)
    tr._transport_energy()
    A, B, C = (m.regulator.energy for m in mems)
    assert A < 0.9 and C > 0.1, f"flow dir wrong: A={A:.2f}, C={C:.2f}"
    assert abs(B - 0.5) < 1e-9, f"B changed unexpectedly: {B:.3f}"
    print(f"  PASS flow both directions A={A:.2f}, B={B:.2f}, C={C:.2f}")


def test_energy_conserved_up_to_loss():
    """Sum of energies drops only by loss * transferred."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.1])
    tr = TransportLayer(my, diffusion_rate=0.2, loss=0.02)
    total_before = sum(m.regulator.energy for m in mems)
    tr._transport_energy()
    total_after = sum(m.regulator.energy for m in mems)
    loss = (total_before - total_after)
    assert 0.0 < loss < 0.01, f"unexpected loss: {loss:.4f}"
    print(f"  PASS energy conserved     loss={loss:.4f} (2% of 0.16)")


def test_max_per_step_cap():
    """A(1.0)-B(0.0) with rate=0.9 but cap=0.3: single transfer <= 0.3."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [1.0, 0.0])
    tr = TransportLayer(my, diffusion_rate=0.9, loss=0.0,
                        max_per_step=0.3)
    tr._transport_energy()
    A, B = mems[0].regulator.energy, mems[1].regulator.energy
    assert abs((1.0 - A) - 0.3) < 1e-9, f"cap violated: A lost {1.0 - A:.3f}"
    print(f"  PASS max per step cap     0.300 transferred")


def test_no_negative_energy():
    """Many hungry children of a starving parent: no agent goes negative."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.05, 0.0, 0.0, 0.0, 0.0],
                            positions=[(50, 50), (40, 50), (60, 50),
                                       (50, 40), (50, 60)])
    # Re-wire so all children point at parent 0 (not a chain)
    my.tree = {0: None, 1: 0, 2: 0, 3: 0, 4: 0}
    tr = TransportLayer(my, diffusion_rate=0.5, loss=0.0, max_per_step=1.0)
    tr._transport_energy()
    for m in mems:
        assert m.regulator.energy >= 0.0, f"negative: {m.regulator.energy}"
    print(f"  PASS no negative energy   min E={min(m.regulator.energy for m in mems):.3f}")


def test_convergence():
    """A(0.9)-B(0.1) over many steps converges to a common level."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.1])
    # Immobilize so metabolism doesn't interfere with transport dynamics
    for m in mems:
        m.regulator.metabolism_rate = 0.0
    tr = TransportLayer(my, diffusion_rate=0.2, loss=0.0)
    for _ in range(60):
        tr._transport_energy()
    A, B = mems[0].regulator.energy, mems[1].regulator.energy
    assert abs(A - B) < 0.05, f"did not converge: A={A:.3f}, B={B:.3f}"
    print(f"  PASS convergence          A={A:.2f}, B={B:.2f}")


def test_dead_agent_breaks_chain():
    """If middle of A-B-C dies, no flow A->C."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.5, 0.1])
    # Kill B
    mems[1].regulator.integrity = 0.0
    mems[1].regulator.dead = True
    my.agents.remove(mems[1])
    my.dead_agents.append(mems[1])
    tr = TransportLayer(my)
    edges = list(tr._edges())
    assert edges == [], f"edges not broken: {edges}"
    e_c_before = mems[2].regulator.energy
    tr._transport_energy()
    assert abs(mems[2].regulator.energy - e_c_before) < 1e-9, "C got energy"
    print("  PASS dead breaks chain")


def test_stress_signal_propagates():
    """Starved child raises its parent's stress_priming."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.9, 0.05])
    # Isolate: disable energy diffusion so energies don't equalize
    tr = TransportLayer(my, diffusion_rate=0.0,
                        stress_signal_gain=0.05,
                        stress_signal_decay=1.0,
                        stress_signal_threshold=0.2)
    p0 = mems[0].stress_priming
    for _ in range(10):
        tr._signal_stress()
    p1 = mems[0].stress_priming
    assert p1 > p0, f"priming did not rise: {p0:.3f} -> {p1:.3f}"
    print(f"  PASS stress signal        parent priming {p0:.2f} -> {p1:.2f}")


def test_stress_signal_no_signal_when_healthy():
    """No signal when both endpoints are healthy."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain(field, [0.8, 0.7])
    tr = TransportLayer(my, diffusion_rate=0.0,
                        stress_signal_decay=1.0)
    p0a, p0b = mems[0].stress_priming, mems[1].stress_priming
    for _ in range(20):
        tr._signal_stress()
    assert mems[0].stress_priming == p0a
    assert mems[1].stress_priming == p0b
    print("  PASS no signal when healthy")


def test_child_rescued_by_parent():
    """Key test: transport keeps a starving child alive.

    Two identical chains, one with transport and one without.
    The child in the transported case ends in far better shape.
    """
    # Run both cases on identical (immobile) setups
    def run(transport_on):
        field = NutrientField(100, 100, initial=0.0)
        # Rich patch at parent location only
        field.add_gaussian(20, 50, amplitude=20.0, sigma=8.0)
        my, mems = _build_chain(field, [0.9, 0.1],
                                positions=[(20, 50), (80, 50)])
        # Give the parent intake from the rich field, child gets nothing
        tr = TransportLayer(my, diffusion_rate=0.2, loss=0.02,
                            enable_stress_signal=False)
        if not transport_on:
            tr.diffusion_rate = 0.0
        for _ in range(300):
            tr.step(field)
            if len(my.agents) <= 1 and _agent_by_id(my, 1).dead:
                break
        child = _agent_by_id(my, 1)
        return child.regulator.energy, child.regulator.integrity, child.dead

    e_iso, i_iso, dead_iso = run(transport_on=False)
    e_conn, i_conn, dead_conn = run(transport_on=True)

    assert dead_iso or i_iso < 0.5, \
        f"isolated case not dying: I={i_iso:.2f}, dead={dead_iso}"
    assert not dead_conn and i_conn > 0.9, \
        f"connected case not healthy: I={i_conn:.2f}, dead={dead_conn}"
    print(f"  PASS child rescued        isolated E={e_iso:.2f} I={i_iso:.2f} "
          f"| transported E={e_conn:.2f} I={i_conn:.2f}")


def test_full_stack_still_chemotaxes():
    """Bricks 1+2+3+4+5 stack still climbs a clean gradient."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    agent = HyphalAgent(20, 50, heading=0.0, noise=0.02, speed=0.5,
                        consumption_rate=0.0)
    reg = ViabilityRegulator(agent, initial_energy=0.9)
    mem = StructuralMemory(reg)
    my = Mycelium(mem, branch_prob=0.0)
    tr = TransportLayer(my)
    for _ in range(200):
        tr.step(field)
    assert mem.x > 40, f"failed to climb: x={mem.x:.1f}"
    print(f"  PASS chemotaxis intact    final=({mem.x:.1f}, {mem.y:.1f})")


def run_all_tests():
    print("=" * 68)
    print(" Brick 5 — Transport Layer Validation")
    print("=" * 68)
    test_no_edges_no_flow()
    test_no_flow_equal_energies()
    test_flow_follows_gradient()
    test_flow_both_directions()
    test_energy_conserved_up_to_loss()
    test_max_per_step_cap()
    test_no_negative_energy()
    test_convergence()
    test_dead_agent_breaks_chain()
    test_stress_signal_propagates()
    test_stress_signal_no_signal_when_healthy()
    test_child_rescued_by_parent()
    test_full_stack_still_chemotaxes()
    print("=" * 68)
    print(" All tests passed.")
    print("=" * 68)


# ============================================================
# Demo
# ============================================================

def demo():
    """A colony starts in the middle of the field and grows in
    both directions. The left branch hits a rich patch and starts
    exporting energy; the right branch would starve without
    transport but is kept alive by the left via the network."""
    np.random.seed(42)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(20, 50, amplitude=25.0, sigma=12.0)   # rich, left
    field.add_gaussian(80, 50, amplitude=3.0, sigma=8.0)     # poor, right
    field.add_gaussian(50, 20, amplitude=8.0, sigma=6.0)     # medium, top
    rng = np.random.RandomState(1)
    field.grid += np.clip(rng.normal(0, 0.4, field.grid.shape), None, None)
    field.grid = np.clip(field.grid, 0.0, None)

    agent = HyphalAgent(50, 50, heading=0.4, speed=0.5, noise=0.10,
                        consumption_rate=0.004)
    reg = ViabilityRegulator(agent, initial_energy=0.75,
                             initial_integrity=1.0)
    mem = StructuralMemory(reg)
    my = Mycelium(mem, branch_prob=0.05, bias_threshold=0.25,
                  max_population=200)
    tr = TransportLayer(my, diffusion_rate=0.20, loss=0.02,
                        max_per_step=0.30)

    for _ in range(600):
        tr.step(field)

    title = (f"Brick 5 — mycelium with transport  "
             f"({len(my.agents)} live, {my.total_born} ever born)")
    visualize(field, tr, title=title)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
