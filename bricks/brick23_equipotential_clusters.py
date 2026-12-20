"""
brick23_equipotential_clusters.py
=================================
Brick 23 of the artificial mycelial network architecture.

Inspired by the "equipotential subgraph" concept from CANOS-Switch
(Zgubič et al., 2026).  In power grids, closed switches create
equipotential subgraphs — connected bus sets that must share voltage
and share power balance.  The constraint emerges from the topology,
not from a learned decision.

Analog in our substrate: strongly-coupled agents (connected by edges
whose conductance exceeds a threshold) form "functional clusters"
that share certain state variables.  This adds "cluster" as a new
organizational level — between individual agent and colony.

Mechanism:
  - Cluster detection: connected components in the "strong edge"
    graph (edges with conductance > threshold).  Union-find.
  - Periodic sync pass (every `sync_every` steps): for each cluster
    of size >= 2, average energy, directional bias, and stress
    priming across members.

Energy is conserved by sync (average preserves total).  Bias and
priming are averaged element-wise.  Sync is idempotent — running
twice changes nothing.

This is a *wrapper* — Brick 23 doesn't subclass or modify any
existing forager.  It wraps one and adds cluster semantics.

What's NOT here (and what makes this honest):
  - No learned topology policy (CANOS-Switch's Switch GNN)
  - No global objective (no loss to minimize)
  - No straight-through estimator (no gradients through decisions)
  - No two-stage decision separation (topology decisions still
    happen during dynamics, not before them)

Those would be future bricks.  Brick 23 is the smallest genuine
connection: one concept from the paper, applied as a constraint.

Dependency: brick1..brick13 (substrate).
"""

import numpy as np
import matplotlib.pyplot as plt


class EquipotentialSubstrate:
    """Adds equipotential cluster sync to any forager with
    `.mycelium.agents` and `.transport._edges()` / `.edge_conductance()`.
    """

    def __init__(self, forager, conductance_threshold=3.0, sync_every=1):
        self.forager = forager
        self.threshold = float(conductance_threshold)
        self.sync_every = int(sync_every)
        self.step_count = 0
        self.sync_count = 0
        self.cluster_history = []   # list of dicts per sync
        self.sync_log = []          # detailed per-sync records

    # --------------------------------------------------------
    # Cluster detection
    # --------------------------------------------------------
    def find_clusters(self):
        """Return {root_id: [agent_ids]} for connected components
        of size >= 2 in the strong-edge graph."""
        live = {a.agent_id: a for a in self.forager.mycelium.agents}
        if not live:
            return {}

        parent = {}

        def find(x):
            while parent.get(x, x) != x:
                parent[x] = parent.get(parent[x], parent[x])
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        for p, c in self.forager.transport._edges():
            if p not in live or c not in live:
                continue
            try:
                w = self.forager.transport.edge_conductance(p, c)
            except AttributeError:
                w = 1.0
            if w > self.threshold:
                union(p, c)

        clusters = {}
        for aid in live:
            root = find(aid)
            clusters.setdefault(root, []).append(aid)

        return {r: sorted(m) for r, m in clusters.items() if len(m) >= 2}

    # --------------------------------------------------------
    # Sync pass
    # --------------------------------------------------------
    def sync_pass(self):
        """Average energy, bias, priming across each cluster."""
        clusters = self.find_clusters()
        live = {a.agent_id: a for a in self.forager.mycelium.agents}
        records = []

        for root, aids in clusters.items():
            if len(aids) < 2:
                continue
            members = [live[aid] for aid in aids]

            mean_energy = float(np.mean(
                [m.regulator.energy for m in members]))
            mean_bias = np.mean(
                [m.directional_bias for m in members], axis=0)
            mean_priming = float(np.mean(
                [m.stress_priming for m in members]))

            for m in members:
                m.regulator.energy = mean_energy
                m.directional_bias[:] = mean_bias
                m.stress_priming = mean_priming

            records.append({
                "root": root,
                "members": list(aids),
                "mean_energy": mean_energy,
                "mean_priming": mean_priming,
                "mean_bias_norm": float(np.linalg.norm(mean_bias)),
            })

        self.sync_count += 1
        self.cluster_history.append(
            {r: list(m) for r, m in clusters.items()})
        self.sync_log.append({
            "step": self.step_count,
            "n_clusters": len(clusters),
            "n_agents_synced": sum(len(m) for m in clusters.values()),
            "records": records,
        })
        return records

    # --------------------------------------------------------
    # Step
    # --------------------------------------------------------
    def step(self, field, dt=1.0):
        self.forager.step(field, dt)
        self.step_count += 1
        if self.step_count % self.sync_every == 0:
            self.sync_pass()

    # --------------------------------------------------------
    # Pass-throughs
    # --------------------------------------------------------
    @property
    def agents(self):
        return self.forager.mycelium.agents

    @property
    def population(self):
        return len(self.forager.mycelium.agents)

    def positions(self):
        return self.forager.positions()


# ============================================================
# Test helpers
# ============================================================

def _make_chain_forager(n=4, strong_edges=(), weak_conductance=1.0,
                        strong_conductance=5.0):
    """Chain of n agents with controllable conductance per edge.

    strong_edges: iterable of (p, c) tuples to set to strong_conductance.
    """
    from brick1_hyphal_agent import HyphalAgent, NutrientField
    from brick2_viability_regulator import ViabilityRegulator
    from brick3_structural_memory import StructuralMemory
    from brick4_branching_controller import Mycelium
    from brick11_anastomosis import AnastomosisTransportLayer

    field = NutrientField(200, 200, initial=1.0)
    mems = []
    for i in range(n):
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
    my.tree = {i: (None if i == 0 else i - 1) for i in range(n)}
    my.next_id = n
    my.population_history = [n]

    tr = AnastomosisTransportLayer(
        my, anastomosis_radius=0.001,
        conductance_min=0.0, conductance_max=100.0,
        diffusion_rate=0.0, loss=0.0, max_per_step=0.0,
        enable_stress_signal=False)

    strong_set = set()
    for e in strong_edges:
        strong_set.add(frozenset(e))

    for p, c in tr._edges():
        key = frozenset((p, c))
        tr.conductance[key] = (strong_conductance if key in strong_set
                               else weak_conductance)

    class _Forager:
        def __init__(self, mycelium, transport):
            self.mycelium = mycelium
            self.transport = transport

    return _Forager(my, tr), my, tr, field


# ============================================================
# Validation Tests
# ============================================================

def test_cluster_detection_simple():
    """Chain with one strong edge (0-1) → single cluster {0, 1}."""
    forager, my, tr, field = _make_chain_forager(
        n=3, strong_edges=[(0, 1)])
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    clusters = eq.find_clusters()
    assert len(clusters) == 1, f"expected 1 cluster: {clusters}"
    members = list(clusters.values())[0]
    assert members == [0, 1], f"expected [0, 1], got {members}"
    print(f"  PASS simple cluster       clusters={clusters}")


def test_cluster_detection_chain():
    """All-strong chain of 4 → single cluster {0, 1, 2, 3}."""
    forager, my, tr, field = _make_chain_forager(
        n=4, strong_edges=[(0, 1), (1, 2), (2, 3)])
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    clusters = eq.find_clusters()
    assert len(clusters) == 1
    assert list(clusters.values())[0] == [0, 1, 2, 3]
    print(f"  PASS chain cluster        {clusters}")


def test_cluster_detection_two_clusters():
    """Chain with gap → two separate clusters."""
    forager, my, tr, field = _make_chain_forager(
        n=4, strong_edges=[(0, 1), (2, 3)])   # edge 1-2 is weak
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    clusters = eq.find_clusters()
    assert len(clusters) == 2, f"expected 2 clusters: {clusters}"
    sizes = sorted(len(v) for v in clusters.values())
    assert sizes == [2, 2]
    print(f"  PASS two clusters         sizes={sizes}")


def test_sync_equalizes_energy():
    """Two-agent cluster with 0.9 and 0.1 → both become 0.5."""
    forager, my, tr, field = _make_chain_forager(
        n=2, strong_edges=[(0, 1)])
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.1
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    eq.sync_pass()
    assert abs(my.agents[0].regulator.energy - 0.5) < 1e-9
    assert abs(my.agents[1].regulator.energy - 0.5) < 1e-9
    print(f"  PASS energy equalized     E0={my.agents[0].regulator.energy:.2f}, "
          f"E1={my.agents[1].regulator.energy:.2f}")


def test_sync_conserves_energy():
    """Total energy preserved across sync (within floating point)."""
    forager, my, tr, field = _make_chain_forager(
        n=3, strong_edges=[(0, 1), (1, 2)])
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.5
    my.agents[2].regulator.energy = 0.2
    total_before = sum(m.regulator.energy for m in my.agents)
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    eq.sync_pass()
    total_after = sum(m.regulator.energy for m in my.agents)
    assert abs(total_before - total_after) < 1e-9, \
        f"energy not conserved: {total_before:.6f} -> {total_after:.6f}"
    print(f"  PASS energy conserved     total={total_after:.4f}")


def test_sync_equalizes_bias():
    """Bias averaged across cluster."""
    forager, my, tr, field = _make_chain_forager(
        n=2, strong_edges=[(0, 1)])
    my.agents[0].directional_bias[:] = [0.0, 0.2, 0.0, 0.4, 0.0]
    my.agents[1].directional_bias[:] = [0.4, 0.0, 0.0, 0.0, 0.4]
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    eq.sync_pass()
    expected = [0.2, 0.1, 0.0, 0.2, 0.2]
    for i, exp in enumerate(expected):
        assert abs(my.agents[0].directional_bias[i] - exp) < 1e-9
        assert abs(my.agents[1].directional_bias[i] - exp) < 1e-9
    print(f"  PASS bias equalized       both={np.round(my.agents[0].directional_bias, 2)}")


def test_sync_equalizes_priming():
    """Stress priming averaged across cluster."""
    forager, my, tr, field = _make_chain_forager(
        n=2, strong_edges=[(0, 1)])
    my.agents[0].stress_priming = 0.8
    my.agents[1].stress_priming = 0.2
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    eq.sync_pass()
    assert abs(my.agents[0].stress_priming - 0.5) < 1e-9
    assert abs(my.agents[1].stress_priming - 0.5) < 1e-9
    print(f"  PASS priming equalized    both=0.50")


def test_threshold_boundary():
    """Just below threshold: no cluster, no sync."""
    forager, my, tr, field = _make_chain_forager(
        n=2, strong_edges=[], weak_conductance=2.9)  # below 3.0
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.1
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    eq.sync_pass()
    assert abs(my.agents[0].regulator.energy - 0.9) < 1e-9, \
        f"E0 changed despite below threshold: {my.agents[0].regulator.energy}"
    assert abs(my.agents[1].regulator.energy - 0.1) < 1e-9
    print("  PASS threshold boundary   no sync at w=2.9 < 3.0")


def test_sync_idempotent():
    """Running sync twice gives same state."""
    forager, my, tr, field = _make_chain_forager(
        n=3, strong_edges=[(0, 1), (1, 2)])
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.5
    my.agents[2].regulator.energy = 0.2
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    eq.sync_pass()
    after_first = [m.regulator.energy for m in my.agents]
    eq.sync_pass()
    after_second = [m.regulator.energy for m in my.agents]
    for a, b in zip(after_first, after_second):
        assert abs(a - b) < 1e-12, f"not idempotent: {a} vs {b}"
    print(f"  PASS idempotent           after2={[round(x,3) for x in after_second]}")


def test_step_triggers_sync():
    """EquipotentialSubstrate.step triggers sync at scheduled intervals."""
    forager, my, tr, field = _make_chain_forager(
        n=2, strong_edges=[(0, 1)])
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.1
    eq = EquipotentialSubstrate(forager,
                                  conductance_threshold=3.0,
                                  sync_every=2)
    eq.step(field, dt=1.0)
    assert eq.sync_count == 0, f"sync fired too early"
    eq.step(field, dt=1.0)
    assert eq.sync_count == 1, f"sync didn't fire at step 2"
    print(f"  PASS step triggers        sync_count={eq.sync_count}")


def test_cluster_forms_and_dissolves():
    """Cluster appears when conductance rises, dissolves when it falls."""
    forager, my, tr, field = _make_chain_forager(
        n=2, strong_edges=[])
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)

    # Initially weak: no cluster
    clusters = eq.find_clusters()
    assert len(clusters) == 0

    # Raise conductance: cluster forms
    tr.conductance[frozenset((0, 1))] = 5.0
    clusters = eq.find_clusters()
    assert len(clusters) == 1 and clusters[list(clusters.keys())[0]] == [0, 1]

    # Lower conductance: cluster dissolves
    tr.conductance[frozenset((0, 1))] = 1.0
    clusters = eq.find_clusters()
    assert len(clusters) == 0
    print("  PASS cluster forms/dissolves")


def test_backward_compat_no_strong_edges():
    """With no strong edges, behavior is identical to running forager alone."""
    forager, my, tr, field = _make_chain_forager(n=3, strong_edges=[])
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.5
    my.agents[2].regulator.energy = 0.1
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0,
                                  sync_every=1)
    eq.step(field, dt=1.0)   # triggers sync pass but no clusters
    assert eq.sync_count == 1, "sync should have run"
    # No change to energies
    assert abs(my.agents[0].regulator.energy - 0.9) < 1e-9
    assert abs(my.agents[2].regulator.energy - 0.1) < 1e-9
    print("  PASS backward compat      no sync, no change")


def test_cluster_in_grown_colony():
    """Real colony grown from Brick 12 develops clusters."""
    from brick11_anastomosis import AnastomosisMyceliumForager
    from brick1_hyphal_agent import NutrientField

    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(50, 50, amplitude=20.0, sigma=15.0)
    forager = AnastomosisMyceliumForager(
        field, x=50, y=50, branch_prob=0.10, bias_threshold=0.10,
        max_population=40, anastomosis_radius=20.0,
        adaptive_kwargs={"form_anastomosis_every": 2,
                         "reinforce_rate": 2.0,
                         "conductance_max": 50.0,
                         "flux_threshold": 0.002})
    for _ in range(200):
        forager.step(field)

    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0,
                                  sync_every=5)
    n_clusters = sum(1 for _ in eq.find_clusters().items()
                     if len(_[1]) >= 2)
    assert n_clusters >= 1, \
        f"no clusters formed in grown colony: {eq.find_clusters()}"
    print(f"  PASS real colony clusters n_clusters={n_clusters}, "
          f"pop={len(forager.mycelium.agents)}")


def test_interface_consistent():
    """Expected methods present."""
    forager, my, tr, field = _make_chain_forager(n=2)
    eq = EquipotentialSubstrate(forager)
    for m in ("find_clusters", "sync_pass", "step"):
        assert hasattr(eq, m) and callable(getattr(eq, m))
    for attr in ("step_count", "sync_count", "cluster_history", "sync_log"):
        assert hasattr(eq, attr)
    print("  PASS interface consistent")


def test_determinism():
    """Same setup → same cluster history."""
    def run():
        forager, my, tr, field = _make_chain_forager(
            n=4, strong_edges=[(0, 1), (2, 3)])
        my.agents[0].regulator.energy = 0.9
        my.agents[1].regulator.energy = 0.1
        my.agents[2].regulator.energy = 0.7
        my.agents[3].regulator.energy = 0.3
        eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)
        eq.sync_pass()
        return tuple(m.regulator.energy for m in my.agents)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          final={tuple(round(x, 3) for x in r1)}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 23 — Equipotential Substrate Clusters Validation")
    print("=" * 72)
    test_cluster_detection_simple()
    test_cluster_detection_chain()
    test_cluster_detection_two_clusters()
    test_sync_equalizes_energy()
    test_sync_conserves_energy()
    test_sync_equalizes_bias()
    test_sync_equalizes_priming()
    test_threshold_boundary()
    test_sync_idempotent()
    test_step_triggers_sync()
    test_cluster_forms_and_dissolves()
    test_backward_compat_no_strong_edges()
    test_cluster_in_grown_colony()
    test_interface_consistent()
    test_determinism()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two panels:
    Left:  chain with two clusters, showing energy equalization across syncs
    Right: real colony after growth — how many clusters of what sizes?
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: chain with two clusters
    ax = axes[0]
    forager, my, tr, field = _make_chain_forager(
        n=4, strong_edges=[(0, 1), (2, 3)])
    # Initialize distinctly
    my.agents[0].regulator.energy = 0.9
    my.agents[1].regulator.energy = 0.1
    my.agents[2].regulator.energy = 0.7
    my.agents[3].regulator.energy = 0.3
    eq = EquipotentialSubstrate(forager, conductance_threshold=3.0)

    histories = [[] for _ in range(4)]
    for t in range(3):
        eq.sync_pass()
        for i, a in enumerate(my.agents):
            histories[i].append(a.regulator.energy)

    xs = [0, 1, 2]
    for i in range(4):
        ax.plot(xs, histories[i], "o-", lw=2, label=f"agent {i}")
    ax.set_xlabel("sync pass #")
    ax.set_ylabel("energy")
    ax.set_title("Chain with two strong clusters\n"
                 "{0,1} and {2,3} equalize internally")
    ax.legend(); ax.grid(alpha=0.3)

    # Panel 2: colony structure
    ax2 = axes[1]
    from brick11_anastomosis import AnastomosisMyceliumForager
    from brick1_hyphal_agent import NutrientField
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(50, 50, amplitude=20.0, sigma=15.0)
    forager2 = AnastomosisMyceliumForager(
        field, x=50, y=50, branch_prob=0.10, bias_threshold=0.10,
        max_population=40, anastomosis_radius=20.0,
        adaptive_kwargs={"form_anastomosis_every": 2,
                         "reinforce_rate": 2.0,
                         "conductance_max": 50.0,
                         "flux_threshold": 0.002})
    for _ in range(200):
        forager2.step(field)

    eq2 = EquipotentialSubstrate(forager2, conductance_threshold=3.0)
    clusters = eq2.find_clusters()
    sizes = sorted(len(v) for v in clusters.values())

    if clusters:
        ax2.bar(range(len(sizes)), sizes, color="steelblue",
                edgecolor="k", alpha=0.85)
        ax2.set_xticks(range(len(sizes)))
        ax2.set_xticklabels([f"cluster {i}" for i in range(len(sizes))])
        ax2.set_ylabel("size (agents)")
        ax2.set_title(f"Real colony (n={len(forager2.mycelium.agents)})\n"
                     f"{len(sizes)} clusters of sizes {sizes}")
        ax2.grid(alpha=0.3, axis="y")
    else:
        ax2.text(0.5, 0.5, "No clusters at threshold=3.0\n"
                          "try lower threshold",
                ha="center", va="center", transform=ax2.transAxes)
        ax2.set_title(f"Real colony (n={len(forager2.mycelium.agents)})\n"
                     f"no clusters formed")

    plt.suptitle("Brick 23 — Equipotential Substrate Clusters",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
