"""
brick28_cluster_spores.py
=========================
Brick 28 of the artificial mycelial network architecture.

Spores from clusters — carries the CLUSTER's aggregate bias, not
an individual member's bias.

  - ClusterSpore(Spore): subclass with `source_cluster` field
  - sporulate_from_cluster(): looks up source_mem's cluster, computes
    aggregate bias (mean over all members), creates ClusterSpore.
    Falls back to individual sporulation if not in a cluster.

Emergent property: consensus inheritance.  A cluster trained in
heterogeneous conditions produces a spore with *compromise* bias —
a direction neither parent preferred individually.  Child inherits
collective memory.

Dependency: brick1, brick2, brick3, brick23, brick27.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import HyphalAgent, NutrientField
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick23_equipotential_clusters import EquipotentialSubstrate
from brick27_spore_dispersal import (
    Spore, SporeField, sporulate, germinate_colony,
)


# ============================================================
# Brick 28a: ClusterSpore
# ============================================================

class ClusterSpore(Spore):
    """A Spore created from a cluster member.  Carries aggregate
    bias (mean over all cluster members), not the individual's bias.
    `source_cluster` records the cluster ID for lineage tracking."""

    def __init__(self, *args, source_cluster=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.source_cluster = source_cluster


# ============================================================
# Brick 28b: Cluster lookup + sporulation
# ============================================================

def _get_mems_map(cluster_provider):
    """Get dict of agent_id -> mem from cluster_provider."""
    if cluster_provider is None:
        return {}
    if hasattr(cluster_provider, 'forager'):
        f = cluster_provider.forager
        if hasattr(f, 'mycelium'):
            return {a.agent_id: a for a in f.mycelium.agents}
        if hasattr(f, 'agents'):
            return {a.agent_id: a for a in f.agents}
    if hasattr(cluster_provider, 'mycelium'):
        return {a.agent_id: a for a in cluster_provider.mycelium.agents}
    if hasattr(cluster_provider, 'agents'):
        return {a.agent_id: a for a in cluster_provider.agents}
    return {}


def _find_cluster_with_mems(cluster_provider, agent_id):
    """Return (cluster_id, [mem, ...]) for the cluster containing
    agent_id, or (None, []) if not found / not in a cluster."""
    if cluster_provider is None or agent_id is None:
        return None, []
    clusters = cluster_provider.find_clusters()
    for root, members in clusters.items():
        if agent_id in members:
            mems_map = _get_mems_map(cluster_provider)
            member_mems = [mems_map[aid] for aid in members
                           if aid in mems_map]
            cluster_id = f"cluster_{min(members)}"
            return cluster_id, member_mems
    return None, []


def sporulate_from_cluster(source_mem, cluster_provider, spore_field,
                            species=None, mutation_rate=0.05, cost=0.3,
                            dormant=True, force=False, x=None, y=None):
    """Create a ClusterSpore whose bias/priming are the cluster's
    aggregate (mean over all members).  Falls back to individual
    sporulation (source_mem's own bias) if source_mem is not in a
    cluster or cluster_provider is None.

    Returns ClusterSpore, or None if insufficient energy.
    """
    if not force and source_mem.regulator.energy < cost:
        return None

    agent_id = getattr(source_mem, "agent_id", None)
    cluster_id, member_mems = _find_cluster_with_mems(
        cluster_provider, agent_id)

    if cluster_id is None or len(member_mems) < 2:
        # Fallback: individual sporulation, but still ClusterSpore
        spore = ClusterSpore(
            species=species,
            directional_bias=source_mem.directional_bias.copy(),
            stress_priming=source_mem.stress_priming,
            x=x if x is not None else source_mem.x,
            y=y if y is not None else source_mem.y,
            parent_id=agent_id if agent_id is not None else -1,
            generation=getattr(source_mem, "generation", 0),
            dormant=dormant,
            source_cluster=None,
        )
        spore.mutate(rate=mutation_rate)
        source_mem.regulator.energy = max(
            0.0, source_mem.regulator.energy - cost)
        spore_field.add(spore)
        return spore

    # Cluster path: aggregate bias and priming
    aggregate_bias = np.mean(
        [m.directional_bias for m in member_mems], axis=0)
    aggregate_priming = float(np.mean(
        [m.stress_priming for m in member_mems]))

    spore = ClusterSpore(
        species=species,
        directional_bias=aggregate_bias,
        stress_priming=aggregate_priming,
        x=x if x is not None else source_mem.x,
        y=y if y is not None else source_mem.y,
        parent_id=cluster_id,
        generation=getattr(source_mem, "generation", 0),
        dormant=dormant,
        source_cluster=cluster_id,
    )
    spore.mutate(rate=mutation_rate)
    source_mem.regulator.energy = max(
        0.0, source_mem.regulator.energy - cost)
    spore_field.add(spore)
    return spore


# ============================================================
# Test helpers
# ============================================================

def _make_substrate(n, strong_edges, weak_w=1.0, strong_w=5.0):
    from brick4_branching_controller import Mycelium
    from brick11_anastomosis import AnastomosisTransportLayer

    field = NutrientField(200, 200, initial=1.0)
    mems = []
    for i in range(n):
        ag = HyphalAgent(20 + 30 * i, 50, heading=0.0, speed=0.0,
                         noise=0.0, consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.9,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else i - 1
        mem.generation = 1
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

    strong_set = {frozenset(e) for e in strong_edges}
    for p, c in tr._edges():
        key = frozenset((p, c))
        tr.conductance[key] = (strong_w if key in strong_set else weak_w)

    class _Forager:
        def __init__(self, mycelium, transport):
            self.mycelium = mycelium
            self.transport = transport
        def step(self, field, dt=1.0):
            pass

    return _Forager(my, tr), my, tr, field


def _setup_cluster_pair(b0, b1):
    """2-member cluster (0, 1) with specified biases."""
    forager, my, tr, field = _make_substrate(
        n=2, strong_edges=[(0, 1)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    my.agents[0].directional_bias[:] = b0
    my.agents[1].directional_bias[:] = b1
    return forager, my, equip


# ============================================================
# Validation Tests
# ============================================================

def test_cluster_spore_aggregate_bias():
    """Cluster with biases [1,0,0,0,0] and [0,0,0,0,1] → spore has [0.5,0,0,0,0.5]."""
    b0 = [1.0, 0.0, 0.0, 0.0, 0.0]
    b1 = [0.0, 0.0, 0.0, 0.0, 1.0]
    forager, my, equip = _setup_cluster_pair(b0, b1)
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, mutation_rate=0.0)
    assert spore is not None
    assert np.allclose(spore.directional_bias,
                       [0.5, 0.0, 0.0, 0.0, 0.5], atol=1e-9), \
        f"aggregate bias wrong: {spore.directional_bias}"
    print(f"  PASS aggregate bias       {np.round(spore.directional_bias, 2)}")


def test_cluster_spore_differs_from_individual():
    """Individual sporulate from member 0 gives member 0's bias;
    cluster sporulate gives aggregate."""
    b0 = [1.0, 0.0, 0.0, 0.0, 0.0]
    b1 = [0.0, 0.0, 0.0, 0.0, 1.0]
    forager, my, equip = _setup_cluster_pair(b0, b1)

    sf_indiv = SporeField()
    spore_indiv = sporulate(
        my.agents[0], sf_indiv, mutation_rate=0.0)

    sf_cluster = SporeField()
    spore_cluster = sporulate_from_cluster(
        my.agents[0], equip, sf_cluster, mutation_rate=0.0)

    assert np.allclose(spore_indiv.directional_bias, b0), \
        f"individual spore wrong: {spore_indiv.directional_bias}"
    assert not np.allclose(spore_cluster.directional_bias, b0), \
        f"cluster spore shouldn't equal individual"
    assert np.allclose(spore_cluster.directional_bias,
                       [0.5, 0.0, 0.0, 0.0, 0.5])
    print(f"  PASS cluster vs individual  "
          f"indiv={spore_indiv.directional_bias[0]:.2f}, "
          f"cluster={spore_cluster.directional_bias[0]:.2f}")


def test_source_cluster_set():
    """source_cluster is 'cluster_0' for members of cluster {0,1}."""
    forager, my, equip = _setup_cluster_pair(
        [1, 0, 0, 0, 0], [0, 0, 0, 0, 1])
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, mutation_rate=0.0)
    assert spore.source_cluster == "cluster_0", \
        f"source_cluster={spore.source_cluster}"
    print(f"  PASS source_cluster set   {spore.source_cluster}")


def test_fallback_when_not_in_cluster():
    """If source_mem is not in a cluster → source_cluster is None,
    bias is source_mem's own."""
    forager, my, tr, field = _make_substrate(n=2, strong_edges=[])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    my.agents[0].directional_bias[:] = [1, 0, 0, 0, 0]
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, mutation_rate=0.0)
    assert spore is not None
    assert spore.source_cluster is None, \
        f"should be None: {spore.source_cluster}"
    assert np.allclose(spore.directional_bias, [1, 0, 0, 0, 0])
    print(f"  PASS fallback no cluster  source_cluster={spore.source_cluster}")


def test_fallback_no_provider():
    """cluster_provider=None → fallback to individual."""
    forager, my, tr, field = _make_substrate(
        n=2, strong_edges=[(0, 1)])
    my.agents[0].directional_bias[:] = [1, 0, 0, 0, 0]
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], None, sf, mutation_rate=0.0)
    assert spore.source_cluster is None
    assert np.allclose(spore.directional_bias, [1, 0, 0, 0, 0])
    print(f"  PASS fallback no provider")


def test_cost_still_applied():
    """Sporulation from cluster still costs source_mem energy."""
    forager, my, equip = _setup_cluster_pair(
        [1, 0, 0, 0, 0], [0, 0, 0, 0, 1])
    e_before = my.agents[0].regulator.energy
    sf = SporeField()
    sporulate_from_cluster(my.agents[0], equip, sf,
                            mutation_rate=0.0, cost=0.4)
    assert abs(my.agents[0].regulator.energy - (e_before - 0.4)) < 1e-9, \
        f"energy={my.agents[0].regulator.energy}"
    print(f"  PASS cost applied         {e_before:.2f} -> "
          f"{my.agents[0].regulator.energy:.2f}")


def test_insufficient_energy():
    """Insufficient energy → returns None."""
    forager, my, equip = _setup_cluster_pair(
        [1, 0, 0, 0, 0], [0, 0, 0, 0, 1])
    my.agents[0].regulator.energy = 0.1
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, cost=0.5, mutation_rate=0.0)
    assert spore is None
    print(f"  PASS insufficient energy  spore=None")


def test_child_germinates_with_aggregate():
    """Germinate the cluster spore → child has aggregate bias."""
    b0 = [1.0, 0.0, 0.0, 0.0, 0.0]
    b1 = [0.0, 0.0, 0.0, 0.0, 1.0]
    forager, my, equip = _setup_cluster_pair(b0, b1)
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, mutation_rate=0.0)
    child = spore.germinate()
    assert child is not None
    assert np.allclose(child.directional_bias,
                       [0.5, 0.0, 0.0, 0.0, 0.5], atol=1e-9), \
        f"child bias wrong: {child.directional_bias}"
    print(f"  PASS child aggregate      {np.round(child.directional_bias, 2)}")


def test_generation_inherits():
    """Child generation = spore's generation + 1."""
    forager, my, equip = _setup_cluster_pair(
        [1, 0, 0, 0, 0], [0, 0, 0, 0, 1])
    my.agents[0].generation = 5
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, mutation_rate=0.0)
    assert spore.generation == 5
    child = spore.germinate()
    assert child.generation == 6, f"child gen={child.generation}"
    print(f"  PASS generation           spore=5, child={child.generation}")


def test_dissolution_after_sporulation_frozen():
    """Cluster dissolves after sporulate; spore still carries
    aggregate (state frozen at sporulation time)."""
    b0 = [1.0, 0.0, 0.0, 0.0, 0.0]
    b1 = [0.0, 0.0, 0.0, 0.0, 1.0]
    forager, my, equip = _setup_cluster_pair(b0, b1)
    sf = SporeField()
    spore = sporulate_from_cluster(
        my.agents[0], equip, sf, mutation_rate=0.0)
    assert np.allclose(spore.directional_bias,
                       [0.5, 0.0, 0.0, 0.0, 0.5])

    # Dissolve cluster
    for p, c in forager.transport._edges():
        forager.transport.conductance[frozenset((p, c))] = 1.0
    # Clusters should now be empty
    assert len(equip.find_clusters()) == 0

    # Spore bias still aggregate
    assert np.allclose(spore.directional_bias,
                       [0.5, 0.0, 0.0, 0.0, 0.5]), \
        f"bias changed after dissolution: {spore.directional_bias}"
    print(f"  PASS dissolution frozen   spore bias preserved")


def test_multiple_clusters_distinct():
    """Two separate clusters produce distinct aggregate spores."""
    forager, my, tr, field = _make_substrate(
        n=4, strong_edges=[(0, 1), (2, 3)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    my.agents[0].directional_bias[:] = [1, 0, 0, 0, 0]
    my.agents[1].directional_bias[:] = [0, 1, 0, 0, 0]
    my.agents[2].directional_bias[:] = [0, 0, 1, 0, 0]
    my.agents[3].directional_bias[:] = [0, 0, 0, 1, 0]
    sf = SporeField()
    s01 = sporulate_from_cluster(my.agents[0], equip, sf,
                                  mutation_rate=0.0)
    s23 = sporulate_from_cluster(my.agents[2], equip, sf,
                                  mutation_rate=0.0)
    assert np.allclose(s01.directional_bias, [0.5, 0.5, 0, 0, 0])
    assert np.allclose(s23.directional_bias, [0, 0, 0.5, 0.5, 0])
    assert s01.source_cluster != s23.source_cluster
    print(f"  PASS two clusters distinct {s01.source_cluster} vs "
          f"{s23.source_cluster}")


def test_determinism():
    """Same setup → same spore bias."""
    def run():
        forager, my, equip = _setup_cluster_pair(
            [0.8, 0.2, 0.0, 0.4, 0.6], [0.2, 0.1, 0.3, 0.5, 0.4])
        sf = SporeField()
        spore = sporulate_from_cluster(
            my.agents[0], equip, sf, mutation_rate=0.05)
        return np.round(spore.directional_bias, 6).tolist()
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1[3]}")


def test_interface_consistent():
    """Expected methods present."""
    spore = ClusterSpore(
        species=None, directional_bias=[0, 0, 0, 0, 0],
        stress_priming=0.0, x=0, y=0, parent_id=0, generation=0,
        source_cluster="cluster_0")
    assert hasattr(spore, "source_cluster")
    assert spore.source_cluster == "cluster_0"
    assert hasattr(spore, "germinate")
    assert hasattr(sporulate_from_cluster, "__call__")
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 28 — Cluster-Aggregate Spores Validation")
    print("=" * 72)
    test_cluster_spore_aggregate_bias()
    test_cluster_spore_differs_from_individual()
    test_source_cluster_set()
    test_fallback_when_not_in_cluster()
    test_fallback_no_provider()
    test_cost_still_applied()
    test_insufficient_energy()
    test_child_germinates_with_aggregate()
    test_generation_inherits()
    test_dissolution_after_sporulation_frozen()
    test_multiple_clusters_distinct()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Compare individual vs cluster sporulation.

    Cluster {M0, M1} with M0 bias=[0,0,0,1,0] (NE-heavy) and
    M1 bias=[0,0,0,0,1] (N-heavy).  Individual sporulations give
    each member's bias.  Cluster sporulation gives the mean [0,0,0,0.5,0.5].
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    b0 = [0.0, 0.0, 0.0, 1.0, 0.0]   # member 0: NE-heavy
    b1 = [0.0, 0.0, 0.0, 0.0, 1.0]   # member 1: N-heavy

    # Panel 1: members' biases + aggregate
    ax = axes[0]
    x = np.arange(5)
    w = 0.25
    ax.bar(x - w, b0, w, label="M0 (bias)", color="steelblue",
            edgecolor="k")
    ax.bar(x, b1, w, label="M1 (bias)", color="seagreen",
            edgecolor="k")
    ax.bar(x + w, [(a + b) / 2 for a, b in zip(b0, b1)], w,
            label="Aggregate (mean)", color="darkorange",
            edgecolor="k")
    ax.set_xticks(x)
    ax.set_xticklabels(["-90°", "-45°", "0°", "+45°", "+90°"])
    ax.set_xlabel("sensor angle")
    ax.set_ylabel("directional bias magnitude")
    ax.set_title("Cluster members and their aggregate bias")
    ax.legend(fontsize=9); ax.grid(alpha=0.3, axis="y")

    # Panel 2: resulting spore biases
    ax2 = axes[1]
    forager, my, equip = _setup_cluster_pair(b0, b1)
    sf_indiv0 = SporeField()
    sf_indiv1 = SporeField()
    sf_cluster = SporeField()
    spore0 = sporulate(my.agents[0], sf_indiv0, mutation_rate=0.0)
    spore1 = sporulate(my.agents[1], sf_indiv1, mutation_rate=0.0)
    spore_c = sporulate_from_cluster(
        my.agents[0], equip, sf_cluster, mutation_rate=0.0)

    ax2.bar(x - w, spore0.directional_bias, w,
             label="individual from M0", color="steelblue",
             edgecolor="k")
    ax2.bar(x, spore1.directional_bias, w,
             label="individual from M1", color="seagreen",
             edgecolor="k")
    ax2.bar(x + w, spore_c.directional_bias, w,
             label="cluster aggregate spore", color="darkorange",
             edgecolor="k")
    ax2.set_xticks(x)
    ax2.set_xticklabels(["-90°", "-45°", "0°", "+45°", "+90°"])
    ax2.set_xlabel("sensor angle")
    ax2.set_ylabel("directional bias magnitude")
    ax2.set_title(f"Spores: individual vs cluster-aggregate\n"
                   f"(source_cluster = {spore_c.source_cluster})")
    ax2.legend(fontsize=9); ax2.grid(alpha=0.3, axis="y")

    plt.suptitle("Brick 28 — Cluster-Aggregate Spores",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
