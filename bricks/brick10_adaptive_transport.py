"""
brick10_adaptive_transport.py
=============================
Brick 10 of the artificial mycelial network architecture.

Wraps TransportLayer (Brick 5) with per-edge conductance and
flux-driven adaptation, following Fricker et al. (2017) §4.3-4.7.

  Each parent-child edge has conductance w_e in [conductance_min,
  conductance_max]. Flux = w_e * diffusion_rate * (E_u - E_v).
  After transport:
    - if |flux| > flux_threshold:  w_e += reinforce_rate * |flux|
    - else (existing edge):         w_e -= decay_rate
  Both clipped to bounds.

This is the Physarum model (§4.7) ported to our tree topology.
Full winner-take-all between parallel paths (§4.3) requires loops,
which Brick 11 (Anastomosis) will add.

Dependency: brick1..brick7.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick5_transport_layer import TransportLayer
from brick6_spitzenkoerper_emulator import SpitzenkoerperEmulator
from brick7_assembly_baseline import MyceliumForager


class AdaptiveTransportLayer(TransportLayer):
    """TransportLayer with per-edge conductance and flux-driven adaptation."""

    def __init__(self, mycelium, *,
                 diffusion_rate=0.20, loss=0.02, max_per_step=0.30,
                 enable_stress_signal=True,
                 stress_signal_threshold=0.20,
                 stress_signal_gain=0.05,
                 stress_signal_decay=0.99,
                 initial_conductance=1.0,
                 conductance_min=0.1,
                 conductance_max=5.0,
                 reinforce_rate=0.5,
                 decay_rate=0.02,
                 flux_threshold=0.01):
        super().__init__(
            mycelium, diffusion_rate=diffusion_rate, loss=loss,
            max_per_step=max_per_step,
            enable_stress_signal=enable_stress_signal,
            stress_signal_threshold=stress_signal_threshold,
            stress_signal_gain=stress_signal_gain,
            stress_signal_decay=stress_signal_decay)

        self.initial_conductance = initial_conductance
        self.conductance_min = conductance_min
        self.conductance_max = conductance_max
        self.reinforce_rate = reinforce_rate
        self.decay_rate = decay_rate
        self.flux_threshold = flux_threshold
        self.conductance = {}

    def _edge_key(self, p, c):
        return frozenset((p, c))

    def edge_conductance(self, p, c):
        """Read-only access. Unknown edges return initial_conductance
        (no auto-init)."""
        return self.conductance.get(self._edge_key(p, c),
                                    self.initial_conductance)

    def total_conductance(self):
        return sum(self.edge_conductance(p, c) for p, c in self._edges())

    def _transport_energy(self):
        live = self._live_map()
        if len(live) < 2:
            return
        E_old = {aid: a.regulator.energy for aid, a in live.items()}

        transfers = []
        fluxes = {}
        for p, c in self._edges():
            w = self.edge_conductance(p, c)
            delta = w * self.diffusion_rate * (E_old[p] - E_old[c])
            delta = float(np.clip(delta, -self.max_per_step,
                                  self.max_per_step))
            key = self._edge_key(p, c)
            if delta != 0.0:
                transfers.append((p, c, delta))
            fluxes[key] = abs(delta)

        self._update_conductances(fluxes)

        if not transfers:
            return

        outflow = {}
        for p, c, delta in transfers:
            if delta > 0:
                outflow[p] = outflow.get(p, 0.0) + delta
            elif delta < 0:
                outflow[c] = outflow.get(c, 0.0) + (-delta)
        scale = {aid: (E_old[aid] / out if out > E_old[aid] else 1.0)
                 for aid, out in outflow.items()}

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

        for a in live.values():
            a.regulator.energy = float(np.clip(a.regulator.energy, 0.0, 1.0))

    def _update_conductances(self, fluxes):
        live_ids = {a.agent_id for a in self.mycelium.agents}
        for p, c in self._edges():
            key = self._edge_key(p, c)
            is_new = key not in self.conductance
            w = self.initial_conductance if is_new else self.conductance[key]
            flux = fluxes.get(key, 0.0)
            if flux > self.flux_threshold:
                w += self.reinforce_rate * flux
            elif not is_new:
                w -= self.decay_rate
            w = float(np.clip(w, self.conductance_min, self.conductance_max))
            self.conductance[key] = w
        self.conductance = {
            k: v for k, v in self.conductance.items()
            if all(aid in live_ids for aid in k)
        }


class AdaptiveMyceliumForager(MyceliumForager):
    """MyceliumForager with AdaptiveTransportLayer (Brick 10)."""

    def __init__(self, field, *, transport_kwargs=None, **kwargs):
        super().__init__(field, **kwargs)
        self.transport = AdaptiveTransportLayer(
            self.mycelium, **(transport_kwargs or {}))
        use_emulator = kwargs.get("use_emulator", True)
        if use_emulator:
            self.stepper = SpitzenkoerperEmulator(self.transport)
        else:
            self.stepper = self.transport


# ============================================================
# Test helpers
# ============================================================

def _build_star(field, energies):
    """Node 0 = root; children 1..N-1 connected to root."""
    n = len(energies)
    center = (field.width / 2, field.height / 2)
    radius = 20.0
    positions = [center]
    for i in range(1, n):
        angle = 2 * np.pi * (i - 1) / max(1, n - 1)
        positions.append((center[0] + radius * np.cos(angle),
                          center[1] + radius * np.sin(angle)))

    mems = []
    for i, (e, (x, y)) in enumerate(zip(energies, positions)):
        ag = HyphalAgent(x, y, heading=0.0, speed=0.0, noise=0.0,
                         consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=e, initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else 0
        mem.generation = 0 if i == 0 else 1
        mems.append(mem)

    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {0: None}
    for i in range(1, n):
        my.tree[i] = 0
    my.next_id = n
    my.population_history = [n]
    return my, mems


# ============================================================
# Validation Tests
# ============================================================

def test_reinforcement_high_flux():
    """Edge with high flux gains conductance."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_star(field, [0.9, 0.1])
    tr = AdaptiveTransportLayer(my, reinforce_rate=0.5, decay_rate=0.02,
                                initial_conductance=1.0)
    tr._transport_energy()
    w = tr.edge_conductance(0, 1)
    assert w > 1.0, f"conductance did not grow: {w}"
    print(f"  PASS reinforcement        1.000 -> {w:.3f}")


def test_decay_low_flux():
    """Edge with zero flux decays after the grace step."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_star(field, [0.5, 0.5])   # equal energies
    tr = AdaptiveTransportLayer(my, decay_rate=0.05)
    tr._transport_energy()
    w1 = tr.edge_conductance(0, 1)
    assert abs(w1 - 1.0) < 1e-9, f"new edge decayed: {w1}"
    tr._transport_energy()
    w2 = tr.edge_conductance(0, 1)
    assert w2 < 1.0, f"existing edge did not decay: {w2}"
    print(f"  PASS decay                step1=1.000 step2={w2:.3f}")


def test_conductance_bounds():
    """Conductance stays in [min, max] across many steps."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_star(field, [1.0, 0.0])
    tr = AdaptiveTransportLayer(my, conductance_min=0.2, conductance_max=2.0,
                                reinforce_rate=5.0, decay_rate=5.0)
    for _ in range(50):
        mems[0].regulator.energy = 1.0
        mems[1].regulator.energy = 0.0
        tr._transport_energy()
        w = tr.edge_conductance(0, 1)
        assert 0.2 <= w <= 2.0, f"out of bounds: {w}"
    print(f"  PASS bounds               final w={w:.3f}")


def test_conductance_divergence():
    """Two edges with different gradients diverge in conductance."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_star(field, [0.9, 0.1, 0.85])
    tr = AdaptiveTransportLayer(
        my, reinforce_rate=0.1, decay_rate=0.05,
        flux_threshold=0.02, initial_conductance=1.0,
        conductance_min=0.1, conductance_max=3.0, max_per_step=0.5)
    for _ in range(50):
        mems[0].regulator.energy = 0.9
        mems[1].regulator.energy = 0.1
        mems[2].regulator.energy = 0.85
        tr._transport_energy()
    w_A = tr.edge_conductance(0, 1)
    w_B = tr.edge_conductance(0, 2)
    assert w_A > 1.0, f"A did not grow: {w_A}"
    assert w_B < 1.0, f"B did not decay: {w_B}"
    assert w_A > w_B * 3, f"not enough divergence: {w_A:.2f} vs {w_B:.2f}"
    print(f"  PASS divergence           w_A={w_A:.2f} w_B={w_B:.2f}")


def test_efficiency_improvement():
    """Adaptive transport moves more flux than uniform at fixed energies."""
    def measure(tr, mems, steps=20):
        total = 0.0
        for _ in range(steps):
            mems[0].regulator.energy = 0.9
            mems[1].regulator.energy = 0.1
            before = sum(m.regulator.energy for m in mems)
            tr._transport_energy()
            after = sum(m.regulator.energy for m in mems)
            total += (before - after)
        return total

    field = NutrientField(100, 100, initial=1.0)
    my_adapt, mems_adapt = _build_star(field, [0.9, 0.1])
    tr_adapt = AdaptiveTransportLayer(my_adapt, reinforce_rate=0.5,
                                      max_per_step=1.0)
    my_unif, mems_unif = _build_star(field, [0.9, 0.1])
    tr_unif = TransportLayer(my_unif, diffusion_rate=0.2, max_per_step=1.0)

    flux_adapt = measure(tr_adapt, mems_adapt)
    flux_unif = measure(tr_unif, mems_unif)
    assert flux_adapt > flux_unif * 1.5, \
        f"adaptive {flux_adapt:.4f} not >> uniform {flux_unif:.4f}"
    print(f"  PASS efficiency           adaptive={flux_adapt:.4f} "
          f"uniform={flux_unif:.4f}  "
          f"(ratio={flux_adapt / flux_unif:.1f}x)")


def test_conductance_cleanup():
    """Dead edges removed from conductance dict."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_star(field, [0.9, 0.1, 0.1])
    tr = AdaptiveTransportLayer(my)
    tr._transport_energy()
    assert len(tr.conductance) == 2, f"expected 2 edges, got {len(tr.conductance)}"
    mems[1].regulator.integrity = 0.0
    mems[1].regulator.dead = True
    my.agents.remove(mems[1])
    my.dead_agents.append(mems[1])
    tr._transport_energy()
    assert len(tr.conductance) == 1, f"expected 1 edge, got {len(tr.conductance)}"
    print(f"  PASS cleanup              {len(tr.conductance)} edge remaining")


def test_interface_compatible():
    """AdaptiveTransportLayer is a TransportLayer."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _build_star(field, [0.5, 0.5])
    tr = AdaptiveTransportLayer(my)
    assert isinstance(tr, TransportLayer)
    for attr in ("agents", "tree", "step", "history", "_edges"):
        assert hasattr(tr, attr), f"missing {attr}"
    tr.step(field)
    print("  PASS interface compatible")


def test_full_stack_compatible():
    """AdaptiveMyceliumForager still chemotaxes through the façade."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    forager = AdaptiveMyceliumForager(
        field, x=20, y=50, branch_prob=0.0,
        transport_kwargs={"initial_conductance": 1.0})
    for _ in range(200):
        forager.step(field)
    pos = forager.positions()
    assert len(pos) >= 1 and pos[0, 0] > 40, f"failed chemotaxis: x={pos[0,0]:.1f}"
    print(f"  PASS full stack compat    x={pos[0, 0]:.1f}")


def test_determinism():
    """Same seed → identical total conductance."""
    def run(seed):
        np.random.seed(seed)
        field = NutrientField(100, 100, initial=0.0)
        field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
        forager = AdaptiveMyceliumForager(field, x=20, y=50, branch_prob=0.05)
        for _ in range(100):
            forager.step(field)
        return forager.transport.total_conductance()
    t1 = run(0)
    t2 = run(0)
    assert abs(t1 - t2) < 1e-12, f"nondeterministic: {t1} vs {t2}"
    print(f"  PASS determinism          total={t1:.4f}")


def run_all_tests():
    print("=" * 70)
    print(" Brick 10 — Adaptive Transport Validation")
    print("=" * 70)
    test_reinforcement_high_flux()
    test_decay_low_flux()
    test_conductance_bounds()
    test_conductance_divergence()
    test_efficiency_improvement()
    test_conductance_cleanup()
    test_interface_compatible()
    test_full_stack_compatible()
    test_determinism()
    print("=" * 70)
    print(" All tests passed.")
    print("=" * 70)


# ============================================================
# Demo
# ============================================================

def _draw_tree(ax, mycelium, transport=None, color="steelblue"):
    """Draw parent-child edges. If transport is adaptive, line width
    tracks edge conductance."""
    live = {a.agent_id: a for a in mycelium.agents}
    for child_id, parent_id in mycelium.tree.items():
        if parent_id is None or child_id not in live or parent_id not in live:
            continue
        p = live[parent_id]
        c = live[child_id]
        lw = 0.4
        if isinstance(transport, AdaptiveTransportLayer):
            lw = 0.3 + 1.2 * transport.edge_conductance(parent_id, child_id)
        ax.plot([p.x, c.x], [p.y, c.y], color=color, lw=lw, alpha=0.7,
                zorder=2)


def demo():
    """Run two colonies from the same field — one adaptive, one uniform —
    and visualize edge conductance as line thickness."""
    np.random.seed(42)
    base = NutrientField(100, 100, initial=0.0)
    base.add_gaussian(70, 50, amplitude=20.0, sigma=12.0)
    base.add_gaussian(30, 80, amplitude=5.0, sigma=6.0)

    import copy
    results = []
    for label, adaptive in [("uniform (Brick 5)", False),
                            ("adaptive (Brick 10)", True)]:
        field = copy.deepcopy(base)
        np.random.seed(7)
        if adaptive:
            forager = AdaptiveMyceliumForager(
                field, x=20, y=30, branch_prob=0.05, bias_threshold=0.2,
                max_population=80,
                transport_kwargs={"reinforce_rate": 1.0,
                                  "decay_rate": 0.02,
                                  "flux_threshold": 0.005})
        else:
            forager = MyceliumForager(
                field, x=20, y=30, branch_prob=0.05, bias_threshold=0.2,
                max_population=80)
        total_cond_hist = []
        for _ in range(400):
            forager.step(field)
            if adaptive:
                total_cond_hist.append(forager.transport.total_conductance())
            else:
                total_cond_hist.append(
                    sum(1.0 for _ in forager.transport._edges()))
        results.append((label, field, forager, total_cond_hist))

    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))
    for i, (label, field, forager, hist) in enumerate(results[:2]):
        ax = axes[i]
        ax.imshow(field.grid.T, origin="lower",
                  extent=[0, field.width, 0, field.height],
                  cmap="YlGn", alpha=0.4)
        _draw_tree(ax, forager.mycelium,
                   transport=forager.transport if "adaptive" in label else None,
                   color="darkorange" if "adaptive" in label else "steelblue")
        pos = forager.positions()
        if len(pos):
            ax.scatter(pos[:, 0], pos[:, 1],
                       c=[a.regulator.energy for a in forager.mycelium.agents],
                       cmap="RdYlGn", vmin=0, vmax=1, s=30,
                       edgecolors="k", linewidths=0.4, zorder=5)
        ax.set_title(f"{label}  (pop={len(pos)})")
        ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.set_aspect("equal")

    ax = axes[2]
    for label, _, _, hist in results:
        ax.plot(hist, lw=2,
                color="darkorange" if "adaptive" in label else "steelblue",
                label=label)
    ax.set_xlabel("step")
    ax.set_ylabel("total conductance")
    ax.legend(); ax.grid(alpha=0.3)
    ax.set_title("Network total conductance over time")
    plt.suptitle("Brick 10 — adaptive vs uniform transport", fontsize=13)
    plt.tight_layout(); plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
