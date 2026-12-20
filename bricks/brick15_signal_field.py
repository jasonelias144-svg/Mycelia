"""
brick15_signal_field.py
=======================
Brick 15 of the artificial mycelial network architecture.

Turns SignalRegisters (Brick 14) into a propagating field over the
substrate graph.

  - Signals diffuse along every edge in transport._edges()
    at rate proportional to edge conductance.
  - Per-channel exponential decay.
  - Same interface as SignalRegisters -> endpoints work unchanged.
  - The Brick 14 boundary (different-root isolation) flips to
    different-root communication.

Substrate is READ-ONLY: SignalField never modifies mycelium.agents,
tree, conductance, or cross_edges. It only reads graph topology.

Dependency: brick1..brick12, brick14.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick7_assembly_baseline import MyceliumForager
from brick10_adaptive_transport import AdaptiveMyceliumForager
from brick14_endpoint_agent import PlantEndpoint, SignalRegisters


# ============================================================
# Brick 15: Signal Field
# ============================================================

class SignalField:
    """Signal concentrations on the substrate, with conductance-
    weighted propagation and per-channel decay.

    Interface identical to SignalRegisters (Brick 14):  endpoints
    don't change.

    Propagation is snapshot-then-apply (same discipline as Brick 5):
    all fluxes are computed from the pre-step concentrations, then
    applied symmetrically.  Per-node outflow is scaled so no node
    ever goes negative.
    """

    def __init__(self, substrate, *,
                 diffusion_rate=0.2,
                 decay_rates=None,
                 default_decay=0.05,
                 max_effective_rate=0.5):
        self.substrate = substrate
        self.diffusion_rate = float(diffusion_rate)
        self.decay_rates = dict(decay_rates or {})
        self.default_decay = float(default_decay)
        self.max_effective_rate = float(max_effective_rate)
        self._data = {}

    # --------------------------------------------------------
    # Register interface (drop-in for SignalRegisters)
    # --------------------------------------------------------
    def get(self, agent_id, channel):
        return self._data.get(agent_id, {}).get(channel, 0.0)

    def add(self, agent_id, channel, delta):
        if delta == 0:
            return
        d = self._data.setdefault(agent_id, {})
        new_val = d.get(channel, 0.0) + delta
        if new_val <= 0.0:
            d.pop(channel, None)
            if not d:
                self._data.pop(agent_id, None)
        else:
            d[channel] = new_val

    def set(self, agent_id, channel, value):
        if value <= 0.0:
            self._data.get(agent_id, {}).pop(channel, None)
        else:
            self._data.setdefault(agent_id, {})[channel] = float(value)

    def channels_at(self, agent_id):
        return dict(self._data.get(agent_id, {}))

    def total_concentration(self):
        return sum(v for d in self._data.values() for v in d.values())

    # --------------------------------------------------------
    # Step: propagate, then decay
    # --------------------------------------------------------
    def step(self, dt=1.0):
        self._propagate(dt)
        self._decay(dt)

    # --------------------------------------------------------
    # Propagation
    # --------------------------------------------------------
    def _propagate(self, dt):
        live = self._live_ids()
        edges = [(p, c) for (p, c) in self._edges()
                 if p in live and c in live]
        if not edges:
            return

        all_channels = set()
        for d in self._data.values():
            all_channels.update(d.keys())
        if not all_channels:
            return

        for channel in all_channels:
            conc = {aid: self.get(aid, channel) for aid in live}
            deltas = []
            outflow = {}
            for p, c in edges:
                w = self._edge_weight(p, c)
                r = min(self.diffusion_rate * w, self.max_effective_rate)
                if r <= 0.0:
                    continue
                delta = r * (conc.get(p, 0.0) - conc.get(c, 0.0)) * dt
                if delta == 0.0:
                    continue
                if delta > 0:
                    outflow[p] = outflow.get(p, 0.0) + delta
                else:
                    outflow[c] = outflow.get(c, 0.0) + (-delta)
                deltas.append((p, c, delta))

            scale = {}
            for aid, out in outflow.items():
                avail = conc.get(aid, 0.0)
                if out > avail and out > 0:
                    scale[aid] = avail / out

            for p, c, delta in deltas:
                if delta > 0:
                    s = scale.get(p, 1.0)
                    d = delta * s
                    self.add(p, channel, -d)
                    self.add(c, channel, d)
                else:
                    s = scale.get(c, 1.0)
                    d = -delta * s
                    self.add(c, channel, -d)
                    self.add(p, channel, d)

    def _decay(self, dt):
        for aid in list(self._data.keys()):
            d = self._data[aid]
            for ch in list(d.keys()):
                rate = self.decay_rates.get(ch, self.default_decay)
                d[ch] *= (1.0 - rate * dt)
                if d[ch] < 1e-9:
                    del d[ch]
            if not d:
                del self._data[aid]

    # --------------------------------------------------------
    # Substrate introspection (read-only)
    # --------------------------------------------------------
    def _live_ids(self):
        sub = self.substrate
        if hasattr(sub, "mycelium"):
            return {a.agent_id for a in sub.mycelium.agents}
        if hasattr(sub, "agents"):
            return {a.agent_id for a in sub.agents}
        return set()

    def _edges(self):
        sub = self.substrate
        if hasattr(sub, "transport") and hasattr(sub.transport, "_edges"):
            return list(sub.transport._edges())
        if hasattr(sub, "_edges"):
            return list(sub._edges())
        if hasattr(sub, "mycelium"):
            tree = sub.mycelium.tree
        elif hasattr(sub, "tree"):
            tree = sub.tree
        else:
            return []
        return [(parent, child) for child, parent in tree.items()
                if parent is not None]

    def _edge_weight(self, p, c):
        sub = self.substrate
        if hasattr(sub, "transport") and hasattr(sub.transport, "edge_conductance"):
            return sub.transport.edge_conductance(p, c)
        return 1.0


# ============================================================
# Test helpers
# ============================================================

def _mini_substrate(n_agents):
    """Chain 0-1-...-n-1, immobile, no transport (tree fallback)."""
    mems = []
    for i in range(n_agents):
        ag = HyphalAgent(20 + 30 * i, 50, heading=0.0, speed=0.0,
                         noise=0.0, consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.5,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else i - 1
        mem.generation = i
        mems.append(mem)
    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {i: (None if i == 0 else i - 1) for i in range(n_agents)}
    my.next_id = n_agents
    my.population_history = [n_agents]
    return my


def _frozen_forager(n_agents, use_adaptive=True):
    """Chain substrate with real transport (adaptive or uniform)."""
    field = NutrientField(200, 200, initial=1.0)
    if use_adaptive:
        forager = AdaptiveMyceliumForager(
            field, x=10, y=10, branch_prob=0.0,
            bias_threshold=float("inf"),
            transport_kwargs={"conductance_min": 0.0,
                              "conductance_max": 100.0})
    else:
        forager = MyceliumForager(
            field, x=10, y=10, branch_prob=0.0,
            bias_threshold=float("inf"))

    for a in forager.mycelium.agents:
        a.regulator._base["speed"] = 0.0
        a.agent.speed = 0.0

    for i in range(1, n_agents):
        ag = HyphalAgent(10 + 30 * i, 10, heading=0.0, speed=0.0,
                         noise=0.0, consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.5,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = i - 1
        mem.generation = i
        forager.mycelium.agents.append(mem)
        forager.mycelium.tree[i] = i - 1
    return forager


# ============================================================
# Validation Tests
# ============================================================

def test_single_node_no_propagation():
    """No edges → signal stays put (decays only)."""
    my = _mini_substrate(1)
    field = SignalField(my, default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    for _ in range(10):
        field.step(dt=1.0)
    assert abs(field.get(0, "herbivory") - 1.0) < 1e-9
    print("  PASS single node no propagation")


def test_propagation_along_edge():
    """Signal spreads from node 0 to node 1 along an edge."""
    my = _mini_substrate(2)
    field = SignalField(my, diffusion_rate=0.2, default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    assert field.get(1, "herbivory") == 0.0
    for _ in range(5):
        field.step(dt=1.0)
    assert field.get(1, "herbivory") > 0.1
    print(f"  PASS propagation along edge  node1={field.get(1, 'herbivory'):.3f}")


def test_propagation_conserves_signal():
    """With no decay, total concentration is conserved across edges."""
    my = _mini_substrate(4)
    field = SignalField(my, diffusion_rate=0.2, default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    for _ in range(10):
        field.step(dt=1.0)
    total = field.total_concentration()
    assert abs(total - 1.0) < 1e-9, f"total={total}"
    print(f"  PASS conservation        total={total:.6f}")


def test_per_channel_decay_rates():
    """Herbivory decays faster than quorum."""
    my = _mini_substrate(1)
    field = SignalField(my, diffusion_rate=0.0,
                        decay_rates={"herbivory": 0.5, "quorum": 0.05},
                        default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    field.add(0, "quorum", 1.0)
    for _ in range(5):
        field.step(dt=1.0)
    h = field.get(0, "herbivory")
    q = field.get(0, "quorum")
    assert h < 0.05, f"herbivory should be nearly gone: {h}"
    assert q > 0.5, f"quorum should still be strong: {q}"
    print(f"  PASS per-channel decay   herbivory={h:.4f}, quorum={q:.3f}")


def test_conductance_affects_speed():
    """Higher conductance path delivers faster."""
    def run(w):
        sub = _frozen_forager(4, use_adaptive=True)
        for p, c in sub.transport._edges():
            sub.transport.conductance[frozenset((p, c))] = w
        field = SignalField(sub, diffusion_rate=0.2, default_decay=0.0)
        field.add(0, "herbivory", 1.0)
        for _ in range(3):
            field.step(dt=1.0)
        return field.get(3, "herbivory")

    high = run(5.0)   # r = min(0.2*5, 0.5) = 0.5 (saturated)
    low = run(0.5)    # r = 0.1
    assert high > low * 10, f"high {high:.4f} vs low {low:.4f}"
    print(f"  PASS conductance speed   high={high:.4f}, low={low:.4f}")


def test_endpoints_communicate_across_roots():
    """Brick 14 boundary flip: endpoints at different roots now
    communicate via propagation."""
    my = _mini_substrate(5)   # chain 0-1-2-3-4
    field = SignalField(my, diffusion_rate=0.5, default_decay=0.0)
    emitter = PlantEndpoint(0, [0], "tomato").attach(my)
    receiver = PlantEndpoint(1, [4], "tomato").attach(my)
    emitter.emit(field, "herbivory", 1.0)
    for _ in range(20):
        field.step(dt=1.0)
    sensed = receiver.sense(field, "herbivory")
    assert sensed > 0.05, f"signal didn't propagate: sensed={sensed}"
    print(f"  PASS endpoints across roots  sensed={sensed:.3f}")


def test_latency_scales_with_path_length():
    """Longer paths take longer to deliver signal."""
    def arrival_time(sub, target, threshold=0.05, max_steps=30):
        field = SignalField(sub, diffusion_rate=0.2, default_decay=0.0)
        field.add(0, "herbivory", 1.0)
        for t in range(1, max_steps + 1):
            field.step(dt=1.0)
            if field.get(target, "herbivory") >= threshold:
                return t
        return max_steps + 1

    sub_short = _mini_substrate(3)   # 0-1-2, path length 2
    sub_long = _mini_substrate(6)    # 0-1-2-3-4-5, path length 5
    t_short = arrival_time(sub_short, 2)
    t_long = arrival_time(sub_long, 5)
    assert t_long > t_short, f"long {t_long} not > short {t_short}"
    print(f"  PASS latency vs length   short={t_short} long={t_long}")


def test_loop_graph_conserves_signal():
    """Loop topology conserves signal (with no decay)."""
    sub = _frozen_forager(4, use_adaptive=True)
    # Build triangle among 0,1,2 plus pendant 3
    sub.transport.cross_edges.add(frozenset((1, 2)))
    for p, c in sub.transport._edges():
        sub.transport.conductance[frozenset((p, c))] = 1.0
    field = SignalField(sub, diffusion_rate=0.2, default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    for _ in range(30):
        field.step(dt=1.0)
    total = field.total_concentration()
    assert abs(total - 1.0) < 1e-6, f"total={total}"
    # Should be roughly equalized across connected nodes
    vals = [field.get(i, "herbivory") for i in range(4)]
    assert max(vals) - min(vals) < 0.3, f"not equalized: {vals}"
    print(f"  PASS loop conservation   total={total:.4f}, vals={[round(v,2) for v in vals]}")


def test_interface_compatible_with_registers():
    """SignalField drops into Brick 14 endpoint code unchanged."""
    my = _mini_substrate(3)
    field = SignalField(my, diffusion_rate=0.0, default_decay=0.0)
    ep = PlantEndpoint(0, [0], "tomato").attach(my)
    ep.emit(field, "herbivory", 0.5)
    sensed = ep.sense(field, "herbivory")
    assert abs(sensed - 0.5) < 1e-9, f"sensed={sensed}"
    print("  PASS drop-in for registers")


def test_substrate_unchanged():
    """Propagation is read-only on the substrate."""
    sub = _frozen_forager(4, use_adaptive=True)
    for p, c in sub.transport._edges():
        sub.transport.conductance[frozenset((p, c))] = 1.0

    agents_before = [a.agent_id for a in sub.mycelium.agents]
    tree_before = dict(sub.mycelium.tree)
    cond_before = dict(sub.transport.conductance)

    field = SignalField(sub, diffusion_rate=0.2, default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    for _ in range(20):
        field.step(dt=1.0)

    assert [a.agent_id for a in sub.mycelium.agents] == agents_before
    assert sub.mycelium.tree == tree_before
    assert sub.transport.conductance == cond_before
    print("  PASS substrate unchanged")


def test_dead_agent_blocks_propagation():
    """Dead agent's edge does not propagate (its signal still decays)."""
    my = _mini_substrate(3)
    field = SignalField(my, diffusion_rate=0.5, default_decay=0.0)
    field.add(0, "herbivory", 1.0)
    # Kill agent 1 -> propagates nowhere past it
    my.agents[1].regulator.integrity = 0.0
    my.agents[1].regulator.dead = True
    my.agents.remove(my.agents[1])
    my.dead_agents = [my.agents[1] if False else None]  # skip: just removal
    for _ in range(10):
        field.step(dt=1.0)
    # Node 2 should have essentially 0 (no direct edge to 0)
    assert field.get(2, "herbivory") < 0.01, \
        f"signal reached dead-blocked node: {field.get(2, 'herbivory')}"
    print("  PASS dead agent blocks propagation")


def test_multiple_channels_independent():
    """Different channels propagate independently."""
    my = _mini_substrate(3)
    field = SignalField(my, diffusion_rate=0.3, default_decay=0.0,
                        decay_rates={"herbivory": 0.5, "quorum": 0.0})
    field.add(0, "herbivory", 1.0)
    field.add(0, "quorum", 1.0)
    for _ in range(5):
        field.step(dt=1.0)
    h = field.get(2, "herbivory")
    q = field.get(2, "quorum")
    assert q > h * 2, f"channel decoupling failed: q={q:.3f} h={h:.3f}"
    print(f"  PASS channels independent  q={q:.3f} > h={h:.3f}")


def test_determinism():
    """Same seed → same propagation."""
    def run(seed):
        sub = _frozen_forager(5, use_adaptive=True)
        for p, c in sub.transport._edges():
            sub.transport.conductance[frozenset((p, c))] = 1.0
        field = SignalField(sub, diffusion_rate=0.3, default_decay=0.05)
        field.add(0, "herbivory", 1.0)
        for _ in range(10):
            field.step(dt=1.0)
        return field.total_concentration()
    t1 = run(0)
    t2 = run(0)
    assert abs(t1 - t2) < 1e-12
    print(f"  PASS determinism         total={t1:.6f}")


def test_interface_exposes_expected():
    """All expected methods present."""
    my = _mini_substrate(3)
    field = SignalField(my)
    for m in ("get", "add", "set", "channels_at",
              "total_concentration", "step"):
        assert hasattr(field, m) and callable(getattr(field, m))
    print("  PASS interface consistent")


def test_full_endpoint_scenario():
    """End-to-end: emitter, receiver, propagation, defense response."""
    my = _mini_substrate(6)   # chain 0-1-2-3-4-5
    field = SignalField(my, diffusion_rate=0.5, default_decay=0.0)
    emitter = PlantEndpoint("A", [0], "tomato").attach(my)
    receiver = PlantEndpoint("B", [5], "tomato").attach(my)
    emitter.emit(field, "herbivory", 1.0)
    for _ in range(30):
        field.step(dt=1.0)
    receiver.receive(field, "herbivory")
    assert receiver.defense_readiness > 0.0, \
        f"defense not raised: {receiver.defense_readiness}"
    print(f"  PASS full endpoint scenario  readiness={receiver.defense_readiness:.2f}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 15 — Signal Field Validation")
    print("=" * 72)
    test_single_node_no_propagation()
    test_propagation_along_edge()
    test_propagation_conserves_signal()
    test_per_channel_decay_rates()
    test_conductance_affects_speed()
    test_endpoints_communicate_across_roots()
    test_latency_scales_with_path_length()
    test_loop_graph_conserves_signal()
    test_interface_compatible_with_registers()
    test_substrate_unchanged()
    test_dead_agent_blocks_propagation()
    test_multiple_channels_independent()
    test_determinism()
    test_interface_exposes_expected()
    test_full_endpoint_scenario()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two panels:
       Left:  signal wave through a 6-node chain at several timestamps
       Right: arrival time vs node index for high-w vs low-w paths
    """
    sub = _frozen_forager(6, use_adaptive=True)
    for p, c in sub.transport._edges():
        sub.transport.conductance[frozenset((p, c))] = 1.0

    field = SignalField(sub, diffusion_rate=0.4, default_decay=0.0)
    field.add(0, "herbivory", 1.0)

    timestamps = [0, 2, 4, 8, 15]
    snapshots = []
    current_t = 0
    for target_t in timestamps:
        while current_t < target_t:
            field.step(dt=1.0)
            current_t += 1
        snapshots.append([field.get(i, "herbivory") for i in range(6)])

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Panel 1: heatmap of signal concentration at each timestamp
    ax = axes[0]
    snap = np.array(snapshots)
    im = ax.imshow(snap.T, aspect="auto", cmap="YlOrRd",
                   extent=[0, len(timestamps) - 1, 5.5, -0.5])
    ax.set_xticks(range(len(timestamps)))
    ax.set_xticklabels([f"t={t}" for t in timestamps])
    ax.set_yticks(range(6))
    ax.set_yticklabels([f"node {i}" for i in range(6)])
    ax.set_title("Signal spreads along chain (conc. at each node)")
    plt.colorbar(im, ax=ax, label="herbivory concentration")

    # Panel 2: arrival time vs node index for high vs low conductance
    ax2 = axes[1]
    def arrival_profile(w):
        sub2 = _frozen_forager(6, use_adaptive=True)
        for p, c in sub2.transport._edges():
            sub2.transport.conductance[frozenset((p, c))] = w
        f2 = SignalField(sub2, diffusion_rate=0.3, default_decay=0.0)
        f2.add(0, "herbivory", 1.0)
        arrivals = {0: 0}
        for t in range(1, 31):
            f2.step(dt=1.0)
            for i in range(6):
                if i not in arrivals and f2.get(i, "herbivory") > 0.05:
                    arrivals[i] = t
        return [arrivals.get(i, 31) for i in range(6)]

    high = arrival_profile(4.0)
    low = arrival_profile(0.5)
    xs = list(range(6))
    ax2.plot(xs, high, "o-", color="darkorange", lw=2,
             label="high conductance (w=4)")
    ax2.plot(xs, low, "s-", color="steelblue", lw=2,
             label="low conductance (w=0.5)")
    ax2.set_xlabel("node index")
    ax2.set_ylabel("arrival time (steps)")
    ax2.set_title("Arrival time vs node\n(conductance speeds delivery)")
    ax2.legend()
    ax2.grid(alpha=0.3)

    plt.suptitle("Brick 15 — Signal Field propagation", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
