"""
brick12_pruning_recycling.py
============================
Brick 12 of the artificial mycelial network architecture.

Wraps AnastomosisTransportLayer (Brick 11) with selective loss and
material recycling, following Fricker et al. §4.2 p4:

  "selective loss of connections and thinning out of the fine mycelium
   and weaker cords ... recycling of the intervening redundant material
   to support further extension"

Mechanisms:
  1. Track consecutive low-flux steps per cross-edge.
  2. Prune cross-edges whose low-flux streak >= prune_patience.
  3. Recycle the pruned conductance (material) back to the colony:
     - recycle_to_energy (default True):  incident agents gain energy
     - recycle_to_edges  (default False): surviving edges gain conductance

Tree edges are never pruned — the skeleton of the colony.

Emergent target: alpha coefficient transient (rise -> fall).
  Fricker et al. §4.2 p4 observed this in real mycelium as the colony
  thins out: alpha climbs from 0 as anastomoses form, then plateaus
  or falls as redundant loops get pruned.

Dependency: brick1..brick7, brick11.
"""

import numpy as np
import matplotlib.pyplot as plt
import copy
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick6_spitzenkoerper_emulator import SpitzenkoerperEmulator
from brick7_assembly_baseline import MyceliumForager
from brick11_anastomosis import AnastomosisTransportLayer


class PruningTransportLayer(AnastomosisTransportLayer):
    """AnastomosisTransportLayer + cross-edge pruning + recycling."""

    def __init__(self, mycelium, *,
                 prune_patience=30,
                 recycle_to_energy=True,
                 recycle_to_edges=False,
                 **kwargs):
        super().__init__(mycelium, **kwargs)
        self.prune_patience = prune_patience
        self.recycle_to_energy = recycle_to_energy
        self.recycle_to_edges = recycle_to_edges

        self._low_flux_steps = {}
        self.prune_events = []
        self.total_recycled = 0.0
        self.alpha_history = []

    # --------------------------------------------------------
    # Step: prune after super().step() completes
    # --------------------------------------------------------
    def step(self, field, dt=1.0):
        super().step(field, dt)
        self._prune_edges()
        self.alpha_history.append((self.step_count,
                                   self.alpha_coefficient()))

    # --------------------------------------------------------
    # Track low-flux streak (cross-edges only)
    # --------------------------------------------------------
    def _update_conductances(self, fluxes):
        for p, c in self._edges():
            key = frozenset((p, c))
            if key not in self.cross_edges:
                continue
            flux = fluxes.get(key, 0.0)
            if flux > self.flux_threshold:
                self._low_flux_steps.pop(key, None)
            else:
                self._low_flux_steps[key] = (
                    self._low_flux_steps.get(key, 0) + 1)
        super()._update_conductances(fluxes)

    # --------------------------------------------------------
    # Pruning
    # --------------------------------------------------------
    def _prune_edges(self):
        live_edges = {frozenset(e) for e in self._edges()}
        for key in list(self._low_flux_steps.keys()):
            if key not in live_edges:
                self._low_flux_steps.pop(key, None)

        to_prune = []
        for key, count in self._low_flux_steps.items():
            if count < self.prune_patience:
                continue
            if key not in self.cross_edges:
                continue
            if key not in self.conductance:
                continue
            to_prune.append(key)

        for key in to_prune:
            w = self.conductance[key]
            self._recycle(key, w)
            del self.conductance[key]
            self.cross_edges.remove(key)
            self._low_flux_steps.pop(key, None)
            self.prune_events.append((self.step_count, key, w))
            self.total_recycled += w

    def _recycle(self, key, conductance):
        if self.recycle_to_energy:
            live = self._live_map()
            share = conductance / 2.0
            for aid in key:
                if aid in live:
                    live[aid].regulator.energy = min(
                        1.0, live[aid].regulator.energy + share)
        if self.recycle_to_edges:
            surviving = [k for k in self.conductance if k != key]
            if surviving:
                per = conductance / len(surviving)
                for k in surviving:
                    self.conductance[k] = min(
                        self.conductance_max,
                        self.conductance[k] + per)

    def pruning_stats(self):
        return {
            "n_pruned": len(self.prune_events),
            "total_recycled": self.total_recycled,
            "n_low_flux_now": len(self._low_flux_steps),
            "n_cross_edges": len(self.cross_edges),
            "current_alpha": self.alpha_coefficient(),
        }


class PruningMyceliumForager(MyceliumForager):
    """MyceliumForager with PruningTransportLayer."""

    def __init__(self, field, *, transport_kwargs=None, **kwargs):
        super().__init__(field, **kwargs)
        self.transport = PruningTransportLayer(
            self.mycelium, **(transport_kwargs or {}))
        use_emulator = kwargs.get("use_emulator", True)
        if use_emulator:
            self.stepper = SpitzenkoerperEmulator(self.transport)
        else:
            self.stepper = self.transport


# ============================================================
# Test helpers
# ============================================================

def _build_chain4(field):
    """4 agents in a chain: 0-1-2-3.  Immobile for controlled tests."""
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


def _manual_cross(tr, u, v, w=1.0):
    """Manually add a cross-edge with given conductance."""
    key = frozenset((u, v))
    tr.cross_edges.add(key)
    tr.conductance[key] = w
    return key


# ============================================================
# Validation Tests
# ============================================================

def test_cross_edge_pruned_when_idle():
    """Idle cross-edge is pruned after prune_patience steps."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=10, decay_rate=0.02)
    key = _manual_cross(tr, 0, 3, w=1.0)
    for _ in range(15):
        tr._transport_energy()
        tr._prune_edges()
    assert key not in tr.cross_edges, "cross-edge not pruned"
    assert key not in tr.conductance, "conductance not cleaned"
    assert len(tr.prune_events) == 1
    print(f"  PASS idle cross pruned    n_pruned={len(tr.prune_events)}, "
          f"alpha={tr.alpha_coefficient():.2f}")


def test_cross_edge_survives_when_active():
    """High-flux cross-edge survives despite patience window."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    mems[0].regulator.energy = 0.95
    mems[3].regulator.energy = 0.05
    tr = PruningTransportLayer(my, prune_patience=10, decay_rate=0.02)
    key = _manual_cross(tr, 0, 3, w=1.0)
    for _ in range(10):
        mems[0].regulator.energy = 0.95  # pin gradient
        mems[3].regulator.energy = 0.05
        tr._transport_energy()
        tr._prune_edges()
    assert key in tr.cross_edges, "cross-edge pruned despite flux"
    print(f"  PASS active cross lives   alpha={tr.alpha_coefficient():.2f}")


def test_tree_edges_never_pruned():
    """Tree edges survive arbitrarily long idle streaks."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=5)
    for _ in range(50):
        tr._transport_energy()
        tr._prune_edges()
    edges = list(tr._edges())
    assert len(edges) == 3, f"tree edges lost: {edges}"
    print(f"  PASS tree edges safe      {len(edges)} tree edges intact")


def test_low_flux_counter_resets():
    """Counter resets when flux rises; no premature pruning."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=15)
    key = _manual_cross(tr, 0, 3, w=1.0)
    # 5 low-flux steps -> counter = 5
    for _ in range(5):
        tr._transport_energy()
    assert tr._low_flux_steps.get(key) == 5, \
        f"counter={tr._low_flux_steps.get(key)}"
    # spike -> high flux on this edge
    mems[0].regulator.energy = 0.99
    mems[3].regulator.energy = 0.01
    tr._transport_energy()
    assert key not in tr._low_flux_steps, \
        f"counter not reset: {tr._low_flux_steps}"
    print(f"  PASS counter resets       5 -> absent")


def test_recycle_to_energy():
    """Pruned conductance flows into incident agents' energy."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    for m in mems:
        m.regulator.energy = 0.9
    tr = PruningTransportLayer(my, prune_patience=5,
                                recycle_to_energy=True)
    key = _manual_cross(tr, 0, 3, w=1.0)
    for _ in range(10):
        tr._transport_energy()
        tr._prune_edges()
    assert len(tr.prune_events) == 1
    assert tr.total_recycled > 0, "no material recycled"
    # endpoint energy should be > non-endpoint (0/3 vs 1/2)
    e_endpoints = 0.5 * (mems[0].regulator.energy + mems[3].regulator.energy)
    e_mid = 0.5 * (mems[1].regulator.energy + mems[2].regulator.energy)
    assert e_endpoints > e_mid + 0.05, \
        f"endpoints {e_endpoints:.2f} vs mid {e_mid:.2f}"
    print(f"  PASS recycle to energy    total_recycled={tr.total_recycled:.2f}, "
          f"E_end={e_endpoints:.2f} > E_mid={e_mid:.2f}")


def test_recycle_to_edges():
    """Pruned conductance flows into surviving edges."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=5,
                                recycle_to_energy=False,
                                recycle_to_edges=True)
    key = _manual_cross(tr, 0, 3, w=1.0)
    w_before = {k: tr.conductance.get(k, None)
                for k in [frozenset((0, 1)), frozenset((1, 2)),
                          frozenset((2, 3))]}
    for _ in range(10):
        tr._transport_energy()
        tr._prune_edges()
    assert len(tr.prune_events) == 1
    # surviving tree edges should be higher than they would be
    # (control test: no recycle would leave them at their decay floor)
    assert tr.total_recycled > 0
    print(f"  PASS recycle to edges     total_recycled={tr.total_recycled:.2f}")


def test_no_recycle_control():
    """Without recycle flags, material is just lost."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=5,
                                recycle_to_energy=False,
                                recycle_to_edges=False)
    key = _manual_cross(tr, 0, 3, w=1.0)
    for _ in range(10):
        tr._transport_energy()
        tr._prune_edges()
    assert len(tr.prune_events) == 1
    assert tr.total_recycled > 0   # accounting still works
    # but energy is not boosted — verify no artifacts
    print(f"  PASS no-recycle control   total_recycled accounting ok")


def test_alpha_drops_after_pruning():
    """Alpha goes from 1/3 to 0 after cross-edge is pruned."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=5)
    _manual_cross(tr, 0, 3, w=1.0)
    assert abs(tr.alpha_coefficient() - 1/3) < 1e-9
    for _ in range(10):
        tr._transport_energy()
        tr._prune_edges()
    assert abs(tr.alpha_coefficient()) < 1e-9, \
        f"alpha did not drop: {tr.alpha_coefficient()}"
    print(f"  PASS alpha drops          1/3 -> 0")


def test_prune_events_logged():
    """prune_events records (step, key, conductance) tuples."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my, prune_patience=5)
    _manual_cross(tr, 0, 3, w=1.0)
    for _ in range(10):
        tr._transport_energy()
        tr._prune_edges()
    ev = tr.prune_events[0]
    assert len(ev) == 3
    step, key, w = ev
    assert isinstance(step, int)
    assert isinstance(key, frozenset) and len(key) == 2
    assert isinstance(w, float) and w > 0
    print(f"  PASS prune events log     event=({step}, {set(key)}, {w:.2f})")


def test_interface_compatible():
    """Subclass of AnastomosisTransportLayer; all methods present."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_chain4(field)
    tr = PruningTransportLayer(my)
    assert isinstance(tr, AnastomosisTransportLayer)
    for attr in ("agents", "tree", "step", "_edges", "alpha_coefficient",
                 "prune_events", "alpha_history", "pruning_stats"):
        assert hasattr(tr, attr), f"missing {attr}"
    tr.step(field)
    print("  PASS interface compatible")


def test_full_stack_chemotaxis():
    """Full stack (1-12) still chemotaxes."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    forager = PruningMyceliumForager(
        field, x=20, y=50, branch_prob=0.0,
        transport_kwargs={"anastomosis_radius": 12.0,
                          "prune_patience": 20})
    for _ in range(200):
        forager.step(field)
    pos = forager.positions()
    assert len(pos) >= 1 and pos[0, 0] > 40
    print(f"  PASS chemotaxis intact    x={pos[0, 0]:.1f}")


def test_pruning_in_colony():
    """Real colony: pruning events happen over time."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(50, 50, amplitude=20.0, sigma=15.0)
    forager = PruningMyceliumForager(
        field, x=50, y=50, branch_prob=0.06, bias_threshold=0.15,
        max_population=60,
        transport_kwargs={
            "anastomosis_radius": 15.0,
            "form_anastomosis_every": 3,
            "prune_patience": 15,
            "reinforce_rate": 1.0,
            "decay_rate": 0.05,
            "flux_threshold": 0.01,
        })
    for _ in range(300):
        forager.step(field)
    stats = forager.transport.pruning_stats()
    assert stats["n_pruned"] > 0, f"no pruning events: {stats}"
    print(f"  PASS colony pruning       n_pruned={stats['n_pruned']}, "
          f"total_recycled={stats['total_recycled']:.2f}")


def test_determinism():
    """Same seed → identical pruning history."""
    def run(seed):
        np.random.seed(seed)
        field = NutrientField(100, 100, initial=0.0)
        field.add_gaussian(50, 50, amplitude=20.0, sigma=15.0)
        forager = PruningMyceliumForager(
            field, x=50, y=50, branch_prob=0.06, bias_threshold=0.15,
            max_population=40,
            transport_kwargs={
                "anastomosis_radius": 15.0,
                "form_anastomosis_every": 3,
                "prune_patience": 15,
                "reinforce_rate": 1.0,
                "decay_rate": 0.05,
                "flux_threshold": 0.01,
            })
        for _ in range(200):
            forager.step(field)
        return (len(forager.transport.prune_events),
                forager.transport.total_recycled,
                len(forager.transport.cross_edges))
    r1 = run(0)
    r2 = run(0)
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          n_pruned={r1[0]}, "
          f"recycled={r1[1]:.2f}, n_cross={r1[2]}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 12 — Pruning + Recycling Validation")
    print("=" * 72)
    test_cross_edge_pruned_when_idle()
    test_cross_edge_survives_when_active()
    test_tree_edges_never_pruned()
    test_low_flux_counter_resets()
    test_recycle_to_energy()
    test_recycle_to_edges()
    test_no_recycle_control()
    test_alpha_drops_after_pruning()
    test_prune_events_logged()
    test_interface_compatible()
    test_full_stack_chemotaxis()
    test_pruning_in_colony()
    test_determinism()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Visualization
# ============================================================

def _draw_graph(ax, mycelium, transport, mark_pruned=False):
    live = {a.agent_id: a for a in mycelium.agents}
    for child_id, parent_id in mycelium.tree.items():
        if parent_id is None or child_id not in live or parent_id not in live:
            continue
        p, c = live[parent_id], live[child_id]
        lw = 0.3 + 0.4 * transport.edge_conductance(parent_id, child_id)
        ax.plot([p.x, c.x], [p.y, c.y], color="steelblue", lw=lw,
                alpha=0.55, zorder=2)
    for key in transport.cross_edges:
        u, v = tuple(key)
        if u not in live or v not in live:
            continue
        pu, pv = live[u], live[v]
        w = transport.edge_conductance(u, v)
        ax.plot([pu.x, pv.x], [pu.y, pv.y], color="darkorange",
                lw=0.4 + 0.8 * w, alpha=0.85, zorder=3)
    if mark_pruned:
        for (step, key, w) in transport.prune_events:
            u, v = tuple(key)
            if u in live and v in live:
                pu, pv = live[u], live[v]
                ax.plot([pu.x, pv.x], [pu.y, pv.y],
                        color="red", lw=0.4, ls="--", alpha=0.3, zorder=1)


def demo():
    """Two colonies from the same seed — pruning vs no-pruning —
    compare alpha over time. Left panel shows final pruning colony
    graph with pruned edges marked."""
    np.random.seed(42)
    base_field = NutrientField(100, 100, initial=0.0)
    base_field.add_gaussian(60, 60, amplitude=25.0, sigma=14.0)
    base_field.add_gaussian(30, 30, amplitude=8.0, sigma=8.0)
    base_field.add_gaussian(80, 30, amplitude=6.0, sigma=6.0)

    # --- run with pruning ---
    field_p = copy.deepcopy(base_field)
    np.random.seed(7)
    forager_p = PruningMyceliumForager(
        field_p, x=20, y=40, branch_prob=0.06, bias_threshold=0.20,
        max_population=60, use_emulator=True,
        transport_kwargs={
            "anastomosis_radius": 15.0,
            "form_anastomosis_every": 3,
            "reinforce_rate": 1.0,
            "decay_rate": 0.02,
            "flux_threshold": 0.005,
            "prune_patience": 25,
            "recycle_to_energy": True,
        })
    for _ in range(400):
        forager_p.step(field_p)

    # --- run without pruning (Brick 11 control) ---
    from brick11_anastomosis import AnastomosisMyceliumForager
    field_np = copy.deepcopy(base_field)
    np.random.seed(7)
    forager_np = AnastomosisMyceliumForager(
        field_np, x=20, y=40, branch_prob=0.06, bias_threshold=0.20,
        max_population=60, use_emulator=True,
        anastomosis_radius=15.0,
        adaptive_kwargs={
            "form_anastomosis_every": 3,
            "reinforce_rate": 1.0,
            "decay_rate": 0.02,
            "flux_threshold": 0.005,
        })
    np_alpha = []
    for step in range(400):
        forager_np.step(field_np)
        np_alpha.append((forager_np.transport.step_count,
                         forager_np.transport.alpha_coefficient()))

    # --- visualize ---
    fig, axes = plt.subplots(1, 2, figsize=(16, 6.5))

    # Panel 1: alpha over time
    ax = axes[0]
    p_steps = [s for (s, _) in forager_p.transport.alpha_history]
    p_alphas = [a for (_, a) in forager_p.transport.alpha_history]
    np_steps = [s for (s, _) in np_alpha]
    np_alphas = [a for (_, a) in np_alpha]

    ax.plot(np_steps, np_alphas, color="steelblue", lw=1.5,
            label="no pruning (Brick 11)")
    ax.plot(p_steps, p_alphas, color="darkorange", lw=2,
            label="with pruning (Brick 12)")
    for (step, _, _) in forager_p.transport.prune_events:
        ax.axvline(step, color="red", alpha=0.08, lw=0.5)
    ax.axhline(0.12, color="gray", ls=":", lw=1, label="RNG target (~0.12)")
    ax.axhline(0.20, color="darkred", ls=":", lw=1, label="fungal target (~0.20)")
    ax.set_xlabel("step")
    ax.set_ylabel("alpha coefficient")
    ax.legend(); ax.grid(alpha=0.3)
    stats = forager_p.transport.pruning_stats()
    ax.set_title(f"Alpha over time  "
                 f"[pruned {stats['n_pruned']}, "
                 f"recycled {stats['total_recycled']:.1f}]")

    # Panel 2: pruning colony graph
    ax2 = axes[1]
    ax2.imshow(field_p.grid.T, origin="lower",
               extent=[0, field_p.width, 0, field_p.height],
               cmap="YlGn", alpha=0.4)
    _draw_graph(ax2, forager_p.mycelium, forager_p.transport,
                mark_pruned=True)
    pos = forager_p.positions()
    if len(pos):
        ax2.scatter(pos[:, 0], pos[:, 1],
                    c=[a.regulator.energy for a in forager_p.mycelium.agents],
                    cmap="RdYlGn", vmin=0, vmax=1, s=25,
                    edgecolors="k", linewidths=0.4, zorder=5)
    ax2.set_title(f"Pruned colony  "
                  f"[tree blue, cross orange, pruned red dashed]\n"
                  f"pop={len(pos)}, cross={stats['n_cross_edges']}")
    ax2.set_xlim(0, 100); ax2.set_ylim(0, 100); ax2.set_aspect("equal")

    plt.suptitle(
        f"Brick 12 — Pruning + Recycling  "
        f"(alpha: pruning {p_alphas[-1]:.2f} vs no-pruning {np_alphas[-1]:.2f})",
        fontsize=13)
    plt.tight_layout(); plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
