"""
brick11_anastomosis.py
======================
Brick 11 of the artificial mycelial network architecture.

Wraps AdaptiveTransportLayer (Brick 10) to add cross-edges: an
anastomosis between two live agents that are spatially close but
not already connected via tree or existing cross-edge.

  - mycelium.tree stays intact (memory inheritance, momentum inflow)
  - transport.cross_edges: set of frozenset({u, v}) pairs
  - transport.conductance covers both tree and cross edges
  - transport._edges() yields tree edges + cross-edges
  - transport.alpha_coefficient() = loops / max_planar_loops

Cross-edge initial conductance = min(avg_u, avg_v) where avg_u is
the mean conductance of edges incident to u (a loop can only be as
strong as its weakest endpoint — Fricker et al. §4.2 p4).

With loops in place, winner-take-all between parallel paths
(Fricker et al. §4.3 p5) now becomes observable.

Dependency: brick1..brick7, brick10.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick6_spitzenkoerper_emulator import SpitzenkoerperEmulator
from brick7_assembly_baseline import MyceliumForager
from brick10_adaptive_transport import AdaptiveTransportLayer


class AnastomosisTransportLayer(AdaptiveTransportLayer):
    """AdaptiveTransportLayer + cross-edges (loop closure)."""

    def __init__(self, mycelium, *, anastomosis_radius=12.0,
                 form_anastomosis_every=1, **kwargs):
        super().__init__(mycelium, **kwargs)
        self.anastomosis_radius = anastomosis_radius
        self.form_anastomosis_every = form_anastomosis_every
        self.cross_edges = set()   # set of frozenset({u, v})

    # --------------------------------------------------------
    # Edge iteration (tree + cross)
    # --------------------------------------------------------
    def _edges(self):
        live = {a.agent_id for a in self.mycelium.agents}
        for child_id, parent_id in self.mycelium.tree.items():
            if parent_id is None:
                continue
            if child_id in live and parent_id in live:
                yield (parent_id, child_id)
        for key in sorted(self.cross_edges, key=lambda s: tuple(sorted(s))):
            if len(key) != 2:
                continue
            u, v = sorted(key)
            if u in live and v in live:
                yield (u, v)

    # --------------------------------------------------------
    # Step — form anastomoses over post-move positions, then
    # transport over the resulting graph
    # --------------------------------------------------------
    def step(self, field, dt=1.0):
        self.mycelium.step(field, dt)
        if self.step_count % self.form_anastomosis_every == 0:
            self._form_anastomoses()
        self._transport_energy()
        if self.enable_stress_signal:
            self._signal_stress()
        self.history.append(self._snapshot())

    # --------------------------------------------------------
    # Cross-edge formation
    # --------------------------------------------------------
    def _form_anastomoses(self):
        live_ids = {a.agent_id for a in self.mycelium.agents}
        # cleanup dead endpoints
        self.cross_edges = {
            k for k in self.cross_edges
            if len(k) == 2 and all(aid in live_ids for aid in k)
        }
        # existing tree edges as frozensets
        tree_keys = set()
        for child_id, parent_id in self.mycelium.tree.items():
            if parent_id is not None:
                tree_keys.add(frozenset((parent_id, child_id)))
        # agent-level mean incident conductance (computed once)
        agent_cond = self._agent_conductances()

        agents = self.mycelium.agents
        n = len(agents)
        for i in range(n):
            ai = agents[i]
            for j in range(i + 1, n):
                aj = agents[j]
                key = frozenset((ai.agent_id, aj.agent_id))
                if key in tree_keys or key in self.cross_edges:
                    continue
                dist = np.hypot(ai.x - aj.x, ai.y - aj.y)
                if dist >= self.anastomosis_radius:
                    continue
                self.cross_edges.add(key)
                w_u = agent_cond.get(ai.agent_id, 0.0)
                w_v = agent_cond.get(aj.agent_id, 0.0)
                initial_w = (min(w_u, w_v) if (w_u > 0 and w_v > 0)
                             else self.initial_conductance)
                self.conductance[key] = float(np.clip(
                    initial_w, self.conductance_min, self.conductance_max))

    def _agent_conductances(self):
        """Mean incident conductance per agent, from current dict."""
        acc = {}
        for key, w in self.conductance.items():
            for aid in key:
                acc.setdefault(aid, []).append(w)
        return {aid: float(np.mean(vals)) for aid, vals in acc.items()}

    # --------------------------------------------------------
    # Alpha coefficient (Fricker et al. §4.2)
    # --------------------------------------------------------
    def alpha_coefficient(self):
        """Fraction of maximum possible planar loops.

        alpha = (E - V + 1) / (2V - 5)   for V >= 3, connected graph.
        Tree -> alpha = 0.  RNG target ~ 0.12, fungal target ~ 0.20.
        """
        live = {a.agent_id for a in self.mycelium.agents}
        V = len(live)
        if V < 3:
            return 0.0
        E = 0
        for child_id, parent_id in self.mycelium.tree.items():
            if parent_id is not None and child_id in live and parent_id in live:
                E += 1
        for key in self.cross_edges:
            if len(key) == 2 and all(aid in live for aid in key):
                E += 1
        loops = E - V + 1
        max_loops = 2 * V - 5
        if max_loops <= 0:
            return 0.0
        return max(0.0, loops / max_loops)


class AnastomosisMyceliumForager(MyceliumForager):
    """MyceliumForager with AnastomosisTransportLayer."""

    def __init__(self, field, *, anastomosis_radius=12.0,
                 adaptive_kwargs=None, **kwargs):
        super().__init__(field, **kwargs)
        self.transport = AnastomosisTransportLayer(
            self.mycelium,
            anastomosis_radius=anastomosis_radius,
            **(adaptive_kwargs or {}))
        use_emulator = kwargs.get("use_emulator", True)
        if use_emulator:
            self.stepper = SpitzenkoerperEmulator(self.transport)
        else:
            self.stepper = self.transport


# ============================================================
# Test helpers
# ============================================================

def _build_two_siblings(field):
    """3 agents: 0 root, 1 & 2 children of 0. 1 and 2 within radius."""
    positions = {0: (50, 50), 1: (45, 50), 2: (55, 50)}
    mems = []
    for i in (0, 1, 2):
        x, y = positions[i]
        ag = HyphalAgent(x, y, heading=0.0, speed=0.0, noise=0.0,
                         consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.5,
                                  initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else 0
        mem.generation = 0 if i == 0 else 1
        mems.append(mem)
    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    # Repair (Claude, 2026-12-25): a copy, as in Brick 5's _build_chain, so
    # that removing an agent from the colony leaves the test's list whole.
    my.agents = list(mems)
    my.tree = {0: None, 1: 0, 2: 0}
    my.next_id = 3
    my.population_history = [3]
    return my, mems


def _build_chain4(field):
    """4 agents in a chain: 0-1-2-3."""
    positions = [(20, 50), (40, 50), (60, 50), (80, 50)]
    mems = []
    for i, (x, y) in enumerate(positions):
        ag = HyphalAgent(x, y, heading=0.0, speed=0.0, noise=0.0,
                         consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.5,
                                  initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else i - 1
        mem.generation = i
        mems.append(mem)
    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {0: None, 1: 0, 2: 1, 3: 2}
    my.next_id = 4
    my.population_history = [4]
    return my, mems


# ============================================================
# Validation Tests
# ============================================================

def test_cross_edge_forms_when_close():
    """Two siblings within radius -> cross-edge forms."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0)
    tr._form_anastomoses()
    assert frozenset((1, 2)) in tr.cross_edges, \
        f"cross-edge 1-2 not formed: {tr.cross_edges}"
    print(f"  PASS cross-edge forms     cross_edges={tr.cross_edges}")


def test_no_cross_edge_when_far():
    """Two siblings farther than radius -> no cross-edge."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=2.0)
    tr._form_anastomoses()
    assert frozenset((1, 2)) not in tr.cross_edges, \
        f"spurious cross-edge: {tr.cross_edges}"
    print(f"  PASS no cross-edge far    cross_edges={tr.cross_edges}")


def test_no_duplicate_cross_edges():
    """Repeated _form_anastomoses calls do not add duplicates."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0)
    tr._form_anastomoses()
    n1 = len(tr.cross_edges)
    tr._form_anastomoses()
    tr._form_anastomoses()
    n2 = len(tr.cross_edges)
    assert n1 == n2, f"duplicates: {n1} -> {n2}"
    print(f"  PASS no duplicate edges   n={n1}")


def test_tree_preserved():
    """mycelium.tree is untouched by anastomosis."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    original = dict(my.tree)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0)
    tr._form_anastomoses()
    assert my.tree == original, "tree modified by anastomosis"
    print("  PASS tree preserved")


def test_alpha_computation():
    """alpha = (E-V+1)/(2V-5) verified on controlled graphs."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = AnastomosisTransportLayer(my)
    # chain: V=4, E=3, loops=0
    assert tr.alpha_coefficient() == 0.0
    tr.cross_edges.add(frozenset((0, 2)))
    a1 = tr.alpha_coefficient()   # V=4, E=4, loops=1, max=3 -> 1/3
    assert abs(a1 - 1/3) < 1e-9, f"alpha={a1}"
    tr.cross_edges.add(frozenset((1, 3)))
    a2 = tr.alpha_coefficient()   # V=4, E=5, loops=2, max=3 -> 2/3
    assert abs(a2 - 2/3) < 1e-9, f"alpha={a2}"
    print(f"  PASS alpha computation    1 cross={a1:.3f}, 2 cross={a2:.3f}")


def test_alpha_grows_over_time():
    """Real colony: alpha > 0 once anastomoses form."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(50, 50, amplitude=20.0, sigma=15.0)
    forager = AnastomosisMyceliumForager(
        field, x=50, y=50, branch_prob=0.06, bias_threshold=0.15,
        max_population=80, anastomosis_radius=15.0,
        adaptive_kwargs={"form_anastomosis_every": 5})
    for _ in range(400):
        forager.step(field)
    alpha = forager.transport.alpha_coefficient()
    n_cross = len(forager.transport.cross_edges)
    assert alpha > 0.05, f"alpha too low: {alpha:.3f} (cross={n_cross})"
    print(f"  PASS alpha grows          alpha={alpha:.3f} cross_edges={n_cross}")


def test_conductance_initialization():
    """Cross-edge starts at min(avg_u, avg_v)."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0)
    tr.conductance[frozenset((0, 1))] = 2.0
    tr.conductance[frozenset((0, 2))] = 0.5
    tr._form_anastomoses()
    w = tr.edge_conductance(1, 2)
    assert abs(w - 0.5) < 1e-9, f"cross-edge w={w}, expected 0.5"
    print(f"  PASS conductance init     cross-edge w={w:.3f}")


def test_transport_through_cross_edge():
    """Flux flows through a cross-edge."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    mems[0].regulator.energy = 0.95
    mems[1].regulator.energy = 0.95
    mems[2].regulator.energy = 0.05
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0,
                                    diffusion_rate=0.5, loss=0.0)
    tr.cross_edges.add(frozenset((1, 2)))
    for k in (frozenset((0, 1)), frozenset((0, 2)), frozenset((1, 2))):
        tr.conductance[k] = 1.0
    e2_before = mems[2].regulator.energy
    tr._transport_energy()
    e2_after = mems[2].regulator.energy
    assert e2_after > e2_before + 0.1, \
        f"agent 2 barely fed: {e2_before:.3f} -> {e2_after:.3f}"
    print(f"  PASS transport via cross  E_2: {e2_before:.3f} -> {e2_after:.3f}")


def test_winner_take_all():
    """Two parallel paths, one with higher flux, should diverge."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = AnastomosisTransportLayer(
        my, reinforce_rate=0.5, decay_rate=0.05,
        flux_threshold=0.01, conductance_max=100.0)
    tr.cross_edges.add(frozenset((0, 3)))
    for k in (frozenset((0, 1)), frozenset((1, 2)),
              frozenset((2, 3)), frozenset((0, 3))):
        tr.conductance[k] = 1.0
    for _ in range(25):
        mems[0].regulator.energy = 0.9
        mems[3].regulator.energy = 0.1
        tr._transport_energy()
    w_direct = tr.edge_conductance(0, 3)
    w_chain = tr.edge_conductance(0, 1)
    assert w_direct > w_chain * 1.4, \
        f"direct {w_direct:.2f} not >> chain {w_chain:.2f}"
    print(f"  PASS winner-take-all      direct={w_direct:.2f} "
          f"chain={w_chain:.2f} ({w_direct / w_chain:.2f}x)")


def test_interface_compatible():
    """Still a TransportLayer subclass."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0)
    assert isinstance(tr, AdaptiveTransportLayer)
    for attr in ("agents", "tree", "step", "_edges", "alpha_coefficient"):
        assert hasattr(tr, attr), f"missing {attr}"
    tr.step(field)
    print("  PASS interface compatible")


def test_full_stack_chemotaxis():
    """Full stack still chemotaxes with anastomosis enabled."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    forager = AnastomosisMyceliumForager(
        field, x=20, y=50, branch_prob=0.0, anastomosis_radius=12.0)
    for _ in range(200):
        forager.step(field)
    pos = forager.positions()
    assert len(pos) >= 1 and pos[0, 0] > 40
    print(f"  PASS chemotaxis intact    x={pos[0, 0]:.1f}")


def test_dead_agent_cleans_cross_edges():
    """Dead endpoint removes its cross-edges."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_two_siblings(field)
    tr = AnastomosisTransportLayer(my, anastomosis_radius=12.0)
    tr.cross_edges.add(frozenset((1, 2)))
    mems[2].regulator.integrity = 0.0
    mems[2].regulator.dead = True
    my.agents.remove(mems[2])
    my.dead_agents.append(mems[2])
    tr._form_anastomoses()
    assert frozenset((1, 2)) not in tr.cross_edges, "dead cross-edge survives"
    print(f"  PASS dead cleanup         cross_edges={tr.cross_edges}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 11 — Anastomosis Validation")
    print("=" * 72)
    test_cross_edge_forms_when_close()
    test_no_cross_edge_when_far()
    test_no_duplicate_cross_edges()
    test_tree_preserved()
    test_alpha_computation()
    test_alpha_grows_over_time()
    test_conductance_initialization()
    test_transport_through_cross_edge()
    test_winner_take_all()
    test_interface_compatible()
    test_full_stack_chemotaxis()
    test_dead_agent_cleans_cross_edges()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def _draw_graph(ax, mycelium, transport):
    """Tree edges (blue), cross-edges (orange, thickness = conductance)."""
    live = {a.agent_id: a for a in mycelium.agents}
    for child_id, parent_id in mycelium.tree.items():
        if parent_id is None or child_id not in live or parent_id not in live:
            continue
        p, c = live[parent_id], live[child_id]
        lw = 0.3 + 0.4 * transport.edge_conductance(parent_id, child_id)
        ax.plot([p.x, c.x], [p.y, c.y], color="steelblue", lw=lw,
                alpha=0.6, zorder=2)
    for key in transport.cross_edges:
        u, v = tuple(key)
        if u not in live or v not in live:
            continue
        pu, pv = live[u], live[v]
        w = transport.edge_conductance(u, v)
        ax.plot([pu.x, pv.x], [pu.y, pv.y], color="darkorange",
                lw=0.4 + 0.8 * w, alpha=0.85, zorder=3)


def demo():
    """Run a colony with anastomosis; plot graph and alpha over time."""
    np.random.seed(42)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(70, 70, amplitude=25.0, sigma=14.0)
    field.add_gaussian(30, 30, amplitude=8.0, sigma=8.0)

    forager = AnastomosisMyceliumForager(
        field, x=20, y=40, branch_prob=0.06, bias_threshold=0.20,
        max_population=80, anastomosis_radius=15.0,
        adaptive_kwargs={"reinforce_rate": 1.0, "decay_rate": 0.02,
                         "flux_threshold": 0.005,
                         "form_anastomosis_every": 5})

    alphas = []
    for step in range(400):
        forager.step(field)
        if step % 10 == 0:
            alphas.append((step, forager.transport.alpha_coefficient()))

    fig, axes = plt.subplots(1, 2, figsize=(14, 6.5))

    ax = axes[0]
    ax.imshow(field.grid.T, origin="lower",
              extent=[0, field.width, 0, field.height],
              cmap="YlGn", alpha=0.4)
    _draw_graph(ax, forager.mycelium, forager.transport)
    pos = forager.positions()
    if len(pos):
        ax.scatter(pos[:, 0], pos[:, 1],
                   c=[a.regulator.energy for a in forager.mycelium.agents],
                   cmap="RdYlGn", vmin=0, vmax=1, s=25,
                   edgecolors="k", linewidths=0.4, zorder=5)
    ax.set_title(f"Graph: tree (blue) + cross-edges (orange)  "
                 f"[{len(forager.transport.cross_edges)} loops, "
                 f"pop={len(pos)}]")
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.set_aspect("equal")

    ax2 = axes[1]
    steps, a = zip(*alphas)
    ax2.plot(steps, a, "o-", color="darkorange", lw=2)
    ax2.axhline(0.12, color="steelblue", ls="--",
                label="RNG target (~0.12)")
    ax2.axhline(0.20, color="darkred", ls="--",
                label="fungal target (~0.20)")
    ax2.set_xlabel("step")
    ax2.set_ylabel("alpha coefficient")
    ax2.legend(); ax2.grid(alpha=0.3)
    ax2.set_title("Alpha coefficient over time")

    plt.suptitle("Brick 11 — Anastomosis  "
                 "(colony develops loops as agents cluster)",
                 fontsize=13)
    plt.tight_layout(); plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
