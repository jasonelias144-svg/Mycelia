"""
brick24_cluster_signal_attribution.py
=====================================
Brick 24 of the artificial mycelial network architecture.

Cluster-level signal attribution.  When any member of a strongly-
coupled cluster (Brick 23) emits a signal, the signal is attributed
to the CLUSTER — not to the individual member.

Mechanism:
  - ClusterAwareEndpoint wraps TrustAwareEndpoint
  - emit() sends via `field.add_from(cluster_id(), ...)` where
    cluster_id() returns "cluster_{min_members}" if the endpoint's
    roots all belong to a cluster, or self.id otherwise
  - Trust accumulates per cluster_id (Brick 16's TrustModel
    unchanged — sender key is now the cluster ID)
  - Trading is NOT changed (Brick 17 untouched — trade ledger still
    keyed by individual; cluster trade is Brick 25's job)
  - Quorum is NOT changed (Brick 18/19/21 untouched — quorum still
    per-endpoint; cluster quorum is Brick 26's job)

Emergent property: guilt-by-association trust.  One liar in a
cluster drags down the cluster's trust; one reliable member raises
it.  The cluster is now an economic actor.

Dependency: brick14, brick15, brick16, brick23.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import PlantEndpoint, Species
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint, UNKNOWN_SENDER,
)
from brick23_equipotential_clusters import EquipotentialSubstrate


# ============================================================
# Brick 24: ClusterAwareEndpoint
# ============================================================

class ClusterAwareEndpoint(TrustAwareEndpoint):
    """TrustAwareEndpoint with cluster-level signal attribution.

    Requires a `cluster_provider` (EquipotentialSubstrate from Brick 23).
    If cluster_provider is None or the endpoint's roots are not all
    in the same cluster, behaves identically to TrustAwareEndpoint.
    """

    def __init__(self, *args, cluster_provider=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cluster_provider = cluster_provider

    # --------------------------------------------------------
    # Cluster ID lookup
    # --------------------------------------------------------
    def cluster_id(self):
        """Return the cluster ID for this endpoint's roots, or self.id
        if the endpoint is not fully in a cluster.

        A cluster ID is 'cluster_{min_members}' (stable within a run).
        """
        if self.cluster_provider is None:
            return self.id
        clusters = self.cluster_provider.find_clusters()
        for root, members in clusters.items():
            if all(r in members for r in self.roots):
                return f"cluster_{min(members)}"
        return self.id

    def is_in_cluster(self):
        return self.cluster_id() != self.id

    # --------------------------------------------------------
    # Emit (uses cluster ID as sender)
    # --------------------------------------------------------
    def emit(self, field, channel, amount):
        if not hasattr(field, "add_from"):
            return super().emit(field, channel, amount)
        if amount <= 0:
            return True
        cost_per_unit = self.species.emission_cost.get(channel, 0.5)
        total_cost = amount * cost_per_unit
        if total_cost > self.carbon_reserve:
            return False
        self.carbon_reserve -= total_cost
        sender_id = self.cluster_id()
        per_root = amount / len(self.roots)
        for r in self.roots:
            field.add_from(sender_id, r, channel, per_root)
        self.emitted_history.append((channel, amount, total_cost))
        return True


# ============================================================
# Test helpers
# ============================================================

def _make_substrate(n, strong_edges, weak_conductance=1.0,
                     strong_conductance=5.0):
    """Chain of n agents with controllable conductances."""
    from brick1_hyphal_agent import HyphalAgent
    from brick2_viability_regulator import ViabilityRegulator
    from brick3_structural_memory import StructuralMemory
    from brick4_branching_controller import Mycelium
    from brick11_anastomosis import AnastomosisTransportLayer
    from brick1_hyphal_agent import NutrientField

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
        diffusion_rate=0.5, loss=0.0, max_per_step=0.5,
        enable_stress_signal=False)

    strong_set = {frozenset(e) for e in strong_edges}
    for p, c in tr._edges():
        key = frozenset((p, c))
        tr.conductance[key] = (strong_conductance if key in strong_set
                               else weak_conductance)

    class _Forager:
        def __init__(self, mycelium, transport):
            self.mycelium = mycelium
            self.transport = transport
            self._step_count = 0

        def step(self, field, dt=1.0):
            self._step_count += 1

    return _Forager(my, tr), my, tr, field


def _make_species(name):
    return Species(
        name=name,
        defense_sensitivity={"herbivory": 1.0},
        emission_cost={"herbivory": 0.1},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.99,
        defense_decay=0.0,
    )


def _setup_cluster_scenario():
    """Cluster {0, 1, 2} strong, 3 isolated from 2.

    Endpoints E0 (root 0), E1 (root 1), E3 (root 3, isolated).
    """
    forager, my, tr, field = _make_substrate(
        n=4, strong_edges=[(0, 1), (1, 2)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    species = _make_species("tomato")

    E0 = ClusterAwareEndpoint("E0", [0], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E1 = ClusterAwareEndpoint("E1", [1], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E3 = ClusterAwareEndpoint("E3", [3], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E0.attach(forager); E1.attach(forager); E3.attach(forager)
    return forager, sfield, equip, E0, E1, E3


# ============================================================
# Validation Tests
# ============================================================

def test_cluster_id_detected():
    """Endpoint in cluster returns cluster_0 (min member)."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    assert E0.cluster_id() == "cluster_0", f"E0={E0.cluster_id()}"
    assert E1.cluster_id() == "cluster_0", f"E1={E1.cluster_id()}"
    print(f"  PASS cluster id detected  E0={E0.cluster_id()} E1={E1.cluster_id()}")


def test_cluster_id_isolated():
    """Endpoint not in cluster returns self.id."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    assert E3.cluster_id() == "E3", f"E3={E3.cluster_id()}"
    print(f"  PASS cluster id isolated  E3={E3.cluster_id()}")


def test_cluster_id_no_provider():
    """No cluster_provider → self.id."""
    species = _make_species("tomato")
    E = ClusterAwareEndpoint("E", [0], species, cluster_provider=None)
    assert E.cluster_id() == "E"
    print(f"  PASS no provider fallback {E.cluster_id()}")


def test_emission_attributed_to_cluster():
    """E0 emits; sender in field is cluster_0, not E0."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    E0.emit(sfield, "herbivory", 0.5)
    delivered = sfield.delivered_from(0, "herbivory")
    assert "cluster_0" in delivered, f"sender missing: {delivered}"
    assert "E0" not in delivered, f"E0 wrongly listed: {delivered}"
    print(f"  PASS emission attributed  sender={list(delivered.keys())}")


def test_two_members_same_sender():
    """E0 and E1 both emit; both attribute to cluster_0."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    E0.emit(sfield, "herbivory", 0.3)
    E1.emit(sfield, "herbivory", 0.2)
    delivered = sfield.delivered_from(0, "herbivory")
    assert "cluster_0" in delivered
    assert delivered["cluster_0"] > 0.4, \
        f"amounts didn't accumulate: {delivered['cluster_0']}"
    print(f"  PASS two members same sender  cluster_0={delivered['cluster_0']:.2f}")


def test_isolated_emission_unchanged():
    """E3 (isolated) emits; sender is E3."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    E3.emit(sfield, "herbivory", 0.5)
    delivered = sfield.delivered_from(3, "herbivory")
    assert "E3" in delivered, f"E3 not sender: {delivered}"
    assert "cluster_0" not in delivered, f"wrongly attributed: {delivered}"
    print(f"  PASS isolated emission   sender={list(delivered.keys())}")


def test_trust_accumulates_for_cluster():
    """E3 senses cluster_0 emissions, trust accumulates for cluster_0."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    for _ in range(10):
        E0.emit(sfield, "herbivory", 0.5)
        for _ in range(15):
            sfield.step(dt=1.0)
        E3.receive(sfield, "herbivory")
        # Clear field for next round
        sfield._provenance.clear()
    t_cluster = E3.trust_model.trust("cluster_0", "herbivory")
    assert t_cluster > 0.85, f"trust didn't grow: {t_cluster}"
    print(f"  PASS trust for cluster   {t_cluster:.3f}")


def test_trust_not_for_individual():
    """E3's trust for E0 stays at initial (E0 never a sender)."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    for _ in range(10):
        E0.emit(sfield, "herbivory", 0.5)
        for _ in range(15):
            sfield.step(dt=1.0)
        E3.receive(sfield, "herbivory")
        sfield._provenance.clear()
    t_e0 = E3.trust_model.trust("E0", "herbivory")
    t_cluster = E3.trust_model.trust("cluster_0", "herbivory")
    assert t_e0 < 0.6, f"E0 individual trust grew: {t_e0}"
    assert t_cluster > 0.85, f"cluster trust didn't grow: {t_cluster}"
    print(f"  PASS individual unchanged E0 trust={t_e0:.2f}, cluster trust={t_cluster:.2f}")


def test_mixed_roots_reverts():
    """Endpoint with one root in cluster, one not → self.id."""
    forager, my, tr, field = _make_substrate(
        n=4, strong_edges=[(0, 1)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    species = _make_species("tomato")
    # E_mixed has roots 0 (in cluster) and 3 (isolated) — mixed
    E_mixed = ClusterAwareEndpoint(
        "E_mixed", [0, 3], species,
        trust_model=TrustModel(),
        cluster_provider=equip)
    E_mixed.attach(forager)
    # Cluster {0, 1} contains root 0 but not root 3
    # So mixed roots → returns self.id
    assert E_mixed.cluster_id() == "E_mixed", \
        f"mixed roots should return self.id: {E_mixed.cluster_id()}"
    print(f"  PASS mixed roots reverts  {E_mixed.cluster_id()}")


def test_cluster_dissolution_reverts():
    """When cluster breaks (edge conductance drops), endpoint reverts."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    assert E0.cluster_id() == "cluster_0"
    # Break the strong edges
    for p, c in forager.transport._edges():
        forager.transport.conductance[frozenset((p, c))] = 1.0
    assert E0.cluster_id() == "E0", \
        f"should revert: {E0.cluster_id()}"
    print(f"  PASS dissolution reverts  E0={E0.cluster_id()}")


def test_backward_compat_no_provider():
    """No cluster_provider → emission identical to Brick 16."""
    forager, my, tr, field = _make_substrate(
        n=2, strong_edges=[(0, 1)])
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    species = _make_species("tomato")
    E = ClusterAwareEndpoint("E", [0], species,
                              trust_model=TrustModel(),
                              cluster_provider=None)
    E.attach(forager)
    E.emit(sfield, "herbivory", 0.5)
    delivered = sfield.delivered_from(0, "herbivory")
    assert "E" in delivered, f"should use self.id: {delivered}"
    print(f"  PASS backward compat      sender={list(delivered.keys())}")


def test_full_pipeline():
    """Emit → propagate → sense → trust-weighted defense."""
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    # 10 rounds of consistent emissions
    for _ in range(10):
        E0.emit(sfield, "herbivory", 0.5)
        for _ in range(15):
            sfield.step(dt=1.0)
        E3.receive(sfield, "herbivory")
        sfield._provenance.clear()
    # Final emission: E3 senses with trust-weighted effective signal
    E0.emit(sfield, "herbivory", 0.5)
    for _ in range(15):
        sfield.step(dt=1.0)
    effective = E3.sense(sfield, "herbivory")
    assert effective > 0.3, f"effective signal too low: {effective}"
    print(f"  PASS full pipeline        effective sense={effective:.3f}")


def test_guilt_by_association():
    """One liar in a cluster drags down cluster trust."""
    forager, my, tr, field = _make_substrate(
        n=4, strong_edges=[(0, 1), (1, 2)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    species = _make_species("tomato")

    E0 = ClusterAwareEndpoint("E0", [0], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E1 = ClusterAwareEndpoint("E1", [1], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E3 = ClusterAwareEndpoint("E3", [3], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E0.attach(forager); E1.attach(forager); E3.attach(forager)

    # E0 is reliable (consistent 0.5); E1 is erratic (alternates 0.05 / 0.95)
    for i in range(10):
        E0.emit(sfield, "herbivory", 0.5)
        if i % 2 == 0:
            E1.emit(sfield, "herbivory", 0.05)
        else:
            E1.emit(sfield, "herbivory", 0.95)
        for _ in range(15):
            sfield.step(dt=1.0)
        E3.receive(sfield, "herbivory")
        sfield._provenance.clear()

    t_cluster = E3.trust_model.trust("cluster_0", "herbivory")
    # Cluster trust should be lower than what a purely reliable cluster would get
    # (consistent 0.5 → trust 0.92 per Brick 16 test)
    assert t_cluster < 0.92, \
        f"cluster trust didn't reflect liar: {t_cluster}"
    print(f"  PASS guilt by association cluster trust={t_cluster:.3f} "
          f"(vs ~0.92 for pure honest)")


def test_determinism():
    """Same setup + sequence → same result."""
    def run():
        forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
        for _ in range(5):
            E0.emit(sfield, "herbivory", 0.5)
            for _ in range(15):
                sfield.step(dt=1.0)
            E3.receive(sfield, "herbivory")
            sfield._provenance.clear()
        return round(E3.trust_model.trust("cluster_0", "herbivory"), 6)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          trust={r1:.3f}")


def test_interface_consistent():
    """Expected methods present."""
    species = _make_species("tomato")
    E = ClusterAwareEndpoint("E", [0], species, cluster_provider=None)
    for m in ("cluster_id", "is_in_cluster", "emit", "sense", "receive"):
        assert hasattr(E, m) and callable(getattr(E, m))
    assert isinstance(E, TrustAwareEndpoint)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 24 — Cluster-Level Signal Attribution Validation")
    print("=" * 72)
    test_cluster_id_detected()
    test_cluster_id_isolated()
    test_cluster_id_no_provider()
    test_emission_attributed_to_cluster()
    test_two_members_same_sender()
    test_isolated_emission_unchanged()
    test_trust_accumulates_for_cluster()
    test_trust_not_for_individual()
    test_mixed_roots_reverts()
    test_cluster_dissolution_reverts()
    test_backward_compat_no_provider()
    test_full_pipeline()
    test_guilt_by_association()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two panels:
    Left:  trust accumulation curves — cluster_0 vs E0 (individual)
    Right: comparison of sense() behavior — cluster trust vs individual trust
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: trust over rounds
    ax = axes[0]
    forager, sfield, equip, E0, E1, E3 = _setup_cluster_scenario()
    trust_cluster_hist = []
    trust_e0_hist = []
    for i in range(15):
        E0.emit(sfield, "herbivory", 0.5)
        for _ in range(15):
            sfield.step(dt=1.0)
        E3.receive(sfield, "herbivory")
        sfield._provenance.clear()
        trust_cluster_hist.append(
            E3.trust_model.trust("cluster_0", "herbivory"))
        trust_e0_hist.append(
            E3.trust_model.trust("E0", "herbivory"))

    xs = list(range(1, 16))
    ax.plot(xs, trust_cluster_hist, "o-", lw=2, color="darkorange",
            label="trust(cluster_0)")
    ax.plot(xs, trust_e0_hist, "s-", lw=2, color="steelblue",
            label="trust(E0) — individual")
    ax.axhline(0.5, color="gray", ls=":", label="initial trust")
    ax.set_xlabel("round")
    ax.set_ylabel("trust score")
    ax.set_title("Trust accumulates for cluster, not individual\n"
                 "(E0 emits; sender is 'cluster_0', not 'E0')")
    ax.legend(); ax.grid(alpha=0.3)

    # Panel 2: guilt by association
    ax2 = axes[1]
    # Setup: one clean cluster vs one cluster with a liar
    forager, my, tr, field = _make_substrate(
        n=5, strong_edges=[(0, 1), (1, 2), (3, 4)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    species = _make_species("tomato")

    E0 = ClusterAwareEndpoint("E0", [0], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E1 = ClusterAwareEndpoint("E1", [1], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E3 = ClusterAwareEndpoint("E3", [3], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    E4 = ClusterAwareEndpoint("E4", [4], species,
                              trust_model=TrustModel(),
                              cluster_provider=equip)
    for ep in (E0, E1, E3, E4):
        ep.attach(forager)

    # Receiver E3 (isolated? Actually root 3 is in cluster {3, 4}). Let me use
    # E0's cluster as observed by... hmm, let's use a receiver at root 2? no
    # Wait, root 2 is in cluster {0, 1, 2}. Hmm.
    # For receiver, let me use E0 (in cluster 0-1-2) to observe E3's cluster.
    # Actually E3's cluster has 2 members: 3 and 4.
    # For the demo, just track what receiver E0 thinks of cluster_3.

    # Round 1: cluster {0,1,2} = clean (E0 emits consistent 0.5)
    #          cluster {3,4} = has liar (E3 emits consistent 0.5, E4 emits erratic)
    # Observed by E3 (in cluster_3) — wait, E3 is in cluster_3. Let me use E0
    # (in cluster_0) to observe both.

    # Simpler: track receiver E0's trust for cluster_3 (clean vs liar)
    # Just show: after 10 rounds, cluster_3 with liar → trust lower

    # Let's just show one scenario: cluster_3 has a liar
    # Receiver is E0 (isolated? no, root 0 in cluster_0).
    # Hmm, receiver E0 is in cluster_0. It observes cluster_3.

    # Simulate: E3 emits consistently (honest member), E4 emits erratically
    # (liar). Cluster_3 trust drops because of E4's poor behavior.

    t_cluster_3 = []
    for i in range(10):
        E3.emit(sfield, "herbivory", 0.5)
        E4.emit(sfield, "herbivory", 0.05 if i % 2 == 0 else 0.95)
        for _ in range(15):
            sfield.step(dt=1.0)
        E0.receive(sfield, "herbivory")
        sfield._provenance.clear()
        t_cluster_3.append(E0.trust_model.trust("cluster_3", "herbivory"))

    # Compare with a clean cluster_0 (no liar)
    # Reset for a fresh test — simulate honest E1 with E0
    # Actually let me just show trust_cluster_3 curve

    xs2 = list(range(1, 11))
    ax2.plot(xs2, t_cluster_3, "o-", lw=2, color="firebrick",
             label="trust(cluster_3) with 1 liar")
    # Reference: honest-only would be ~0.92
    ax2.axhline(0.92, color="seagreen", ls="--", lw=2,
                label="trust for pure-honest cluster (~0.92)")
    ax2.axhline(0.5, color="gray", ls=":", label="initial trust")
    ax2.set_xlabel("round")
    ax2.set_ylabel("trust score")
    ax2.set_title("Guilt by association\n"
                  "(one liar in cluster → whole cluster discounted)")
    ax2.legend(fontsize=9); ax2.grid(alpha=0.3)

    plt.suptitle("Brick 24 — Cluster-Level Signal Attribution", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
