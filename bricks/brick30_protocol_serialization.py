"""
brick30_protocol_serialization.py
=================================
Brick 30 of the artificial mycelial network architecture.

Extends spores with protocol-layer serialization: trust scores.

  - ProtocolSpore(Spore): adds trust_scores field
  - serialize_trust_scores(trust_model): extract dict from TrustModel
  - ProtocolSpore.from_mem_and_endpoint(): create from both
  - apply_trust_to(trust_model): restore into a fresh TrustModel
  - germinate_with_trust(): full spore→mem+endpoint flow

Emergent property: reputation inheritance.
  Parent's trust in sender X passes to child.
  Child trades with X at parent's rate, not newcomer's rate.

Dependency: brick1..brick3, brick14, brick16, brick27.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import HyphalAgent, NutrientField
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick14_endpoint_agent import PlantEndpoint, Species
from brick16_trust_and_cost import TrustModel, TrustAwareEndpoint
from brick27_spore_dispersal import Spore, SporeField, sporulate


# ============================================================
# Brick 30a: Trust serialization helpers
# ============================================================

def serialize_trust_scores(trust_model):
    """Extract trust_scores dict from a TrustModel (immutable copy)."""
    return dict(trust_model.trust_scores)


def apply_trust_scores(trust_model, trust_scores):
    """Restore trust_scores into a TrustModel.  Overwrites existing
    entries for the same keys."""
    for key, value in trust_scores.items():
        trust_model.trust_scores[key] = float(value)


# ============================================================
# Brick 30b: ProtocolSpore
# ============================================================

class ProtocolSpore(Spore):
    """A Spore that also carries protocol-layer state (trust_scores)."""

    def __init__(self, *args, trust_scores=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.trust_scores = (
            dict(trust_scores) if trust_scores else {})

    # --------------------------------------------------------
    # Serialization entry points
    # --------------------------------------------------------
    @classmethod
    def from_mem_and_endpoint(
        cls, mem, endpoint,
        x=None, y=None, species=None,
        mutation_rate=0.05, cost=0.3,
        dormant=True, force=False,
    ):
        """Create a ProtocolSpore from a StructuralMemory +
        TrustAwareEndpoint pair.

        mem carries bias/priming (Brick 3); endpoint carries
        trust_scores (Brick 16).  Both are captured.
        Returns None if mem has insufficient energy (and not force).
        """
        if not force and mem.regulator.energy < cost:
            return None
        trust_scores = (serialize_trust_scores(endpoint.trust_model)
                        if endpoint.trust_model is not None
                        else {})
        spore = cls(
            species=species,
            directional_bias=mem.directional_bias.copy(),
            stress_priming=mem.stress_priming,
            x=x if x is not None else mem.x,
            y=y if y is not None else mem.y,
            parent_id=getattr(mem, "agent_id", -1),
            generation=getattr(mem, "generation", 0),
            dormant=dormant,
            trust_scores=trust_scores,
        )
        spore.mutate(rate=mutation_rate)
        mem.regulator.energy = max(
            0.0, mem.regulator.energy - cost)
        return spore

    # --------------------------------------------------------
    # Trust application
    # --------------------------------------------------------
    def apply_trust_to(self, trust_model):
        """Restore this spore's trust_scores into a TrustModel."""
        apply_trust_scores(trust_model, self.trust_scores)


# ============================================================
# Brick 30c: Full germination helper
# ============================================================

def germinate_with_trust(spore, endpoint_id, roots, species,
                          endpoint_class=TrustAwareEndpoint,
                          trust_model=None,
                          initial_energy=0.5, noise=0.02,
                          speed=0.5, heading=0.0,
                          **endpoint_kwargs):
    """Germinate a spore into a mem + endpoint pair with trust
    inherited from the spore (if it's a ProtocolSpore).

    Returns (mem, endpoint).  If the spore is not a ProtocolSpore,
    endpoint starts with a fresh TrustModel (initial_trust for all
    senders).  Returns (None, None) if the spore can't germinate.
    """
    mem = spore.germinate(
        initial_energy=initial_energy, noise=noise,
        speed=speed, heading=heading)
    if mem is None:
        return None, None
    if trust_model is None:
        trust_model = TrustModel()
    if isinstance(spore, ProtocolSpore):
        spore.apply_trust_to(trust_model)
    endpoint = endpoint_class(
        endpoint_id=endpoint_id, roots=roots, species=species,
        trust_model=trust_model, **endpoint_kwargs)
    return mem, endpoint


# ============================================================
# Test helpers
# ============================================================

def _make_mem(x=50, y=50, energy=0.9):
    agent = HyphalAgent(x, y, heading=0.0, speed=0.5, noise=0.0)
    reg = ViabilityRegulator(agent, initial_energy=energy)
    mem = StructuralMemory(reg)
    mem.agent_id = 0
    mem.generation = 0
    return mem


def _make_species(name="tomato"):
    return Species(
        name=name,
        defense_sensitivity={"herbivory": 1.0},
        emission_cost={"herbivory": 0.1},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.5,
        defense_decay=0.0,
    )


def _make_minimal_substrate(n=2):
    """Minimal substrate so endpoints can attach."""
    from brick1_hyphal_agent import NutrientField
    from brick4_branching_controller import Mycelium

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
        mem.generation = 0
        mems.append(mem)
    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {i: (None if i == 0 else i - 1) for i in range(n)}
    my.next_id = n
    my.population_history = [n]
    return my


def _make_endpoint_with_trust(endpoint_id, roots, species, trust_scores):
    tm = TrustModel()
    tm.trust_scores = dict(trust_scores)
    ep = TrustAwareEndpoint(
        endpoint_id=endpoint_id, roots=roots, species=species,
        trust_model=tm)
    return ep


# ============================================================
# Validation Tests
# ============================================================

def test_serialize_trust_scores():
    """serialize_trust_scores copies trust_scores dict."""
    tm = TrustModel()
    tm.trust_scores[("A", "herbivory")] = 0.87
    tm.trust_scores[("B", "herbivory")] = 0.45
    out = serialize_trust_scores(tm)
    assert out == {("A", "herbivory"): 0.87,
                   ("B", "herbivory"): 0.45}
    # Mutating the copy shouldn't affect the original
    out[("A", "herbivory")] = 0.10
    assert tm.trust_scores[("A", "herbivory")] == 0.87
    print(f"  PASS serialize trust     {len(out)} entries")


def test_apply_trust_scores():
    """apply_trust_scores restores into a TrustModel."""
    tm = TrustModel()
    scores = {("A", "herbivory"): 0.92, ("C", "quorum"): 0.71}
    apply_trust_scores(tm, scores)
    assert tm.trust_scores == scores
    print(f"  PASS apply trust         {len(scores)} entries restored")


def test_protocol_spore_from_mem_and_endpoint():
    """from_mem_and_endpoint creates ProtocolSpore with both
    mem bias and endpoint trust."""
    mem = _make_mem()
    mem.directional_bias[:] = [0.0, 0.0, 0.0, 0.8, 0.0]
    mem.stress_priming = 0.4
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(),
        {("A", "herbivory"): 0.85, ("B", "herbivory"): 0.60})

    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)
    assert spore is not None
    assert np.allclose(spore.directional_bias,
                       [0.0, 0.0, 0.0, 0.8, 0.0])
    assert spore.stress_priming == 0.4
    assert spore.trust_scores == {("A", "herbivory"): 0.85,
                                   ("B", "herbivory"): 0.60}
    print(f"  PASS from mem+endpoint   bias[3]={spore.directional_bias[3]:.1f}, "
          f"trust keys={len(spore.trust_scores)}")


def test_protocol_spore_requires_energy():
    """Sporulation requires energy (unless force=True)."""
    mem = _make_mem(energy=0.2)
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(),
        {("A", "herbivory"): 0.85})
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, cost=0.5, mutation_rate=0.0)
    assert spore is None
    # Force works
    spore2 = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, cost=0.5, force=True, mutation_rate=0.0)
    assert spore2 is not None
    print("  PASS energy gate         (force=True bypasses)")


def test_protocol_spore_costs_energy():
    """Sporulation deducts energy from mem."""
    mem = _make_mem(energy=0.9)
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(), {})
    e_before = mem.regulator.energy
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, cost=0.3, mutation_rate=0.0)
    assert spore is not None
    assert abs(mem.regulator.energy - (e_before - 0.3)) < 1e-9
    print(f"  PASS sporulation cost    {e_before:.2f} -> "
          f"{mem.regulator.energy:.2f}")


def test_apply_trust_to_fresh_model():
    """apply_trust_to sets trust_scores in a fresh TrustModel."""
    mem = _make_mem()
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(),
        {("A", "herbivory"): 0.9, ("B", "herbivory"): 0.3})
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)
    new_tm = TrustModel()
    assert len(new_tm.trust_scores) == 0
    spore.apply_trust_to(new_tm)
    assert new_tm.trust_scores == {("A", "herbivory"): 0.9,
                                    ("B", "herbivory"): 0.3}
    print(f"  PASS apply to fresh      {len(new_tm.trust_scores)} entries")


def test_apply_trust_overwrites():
    """apply_trust_to overwrites existing entries."""
    mem = _make_mem()
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(),
        {("A", "herbivory"): 0.9})
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)

    existing = TrustModel()
    existing.trust_scores[("A", "herbivory")] = 0.2
    existing.trust_scores[("C", "quorum")] = 0.7

    spore.apply_trust_to(existing)
    assert existing.trust_scores[("A", "herbivory")] == 0.9
    assert existing.trust_scores[("C", "quorum")] == 0.7
    print(f"  PASS overwrites existing  A=0.9, C preserved=0.7")


def test_germinate_with_trust():
    """germinate_with_trust creates endpoint with inherited trust."""
    mem = _make_mem()
    mem.directional_bias[:] = [0.0, 0.0, 0.0, 0.5, 0.0]
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(),
        {("A", "herbivory"): 0.85, ("B", "herbivory"): 0.40})
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)

    child_mem, child_ep = germinate_with_trust(
        spore, endpoint_id="C1", roots=[0], species=_make_species())
    assert child_mem is not None
    assert child_ep is not None
    assert child_mem.directional_bias[3] == 0.5
    assert child_ep.trust_model.trust_scores == {
        ("A", "herbivory"): 0.85, ("B", "herbivory"): 0.40}
    print(f"  PASS germinate w/ trust  child has {len(child_ep.trust_model.trust_scores)} "
          f"trust entries")


def test_germinate_non_protocol_spore():
    """germinate_with_trust on plain Spore → endpoint with empty trust."""
    mem = _make_mem()
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(), {("A", "herbivory"): 0.9})
    plain_spore = sporulate(mem, SporeField(), mutation_rate=0.0)

    child_mem, child_ep = germinate_with_trust(
        plain_spore, endpoint_id="C1", roots=[0], species=_make_species())
    assert child_mem is not None
    assert child_ep.trust_model.trust_scores == {}
    print(f"  PASS non-protocol spore  child trust={len(child_ep.trust_model.trust_scores)}")


def test_inherited_trust_affects_effective_signal():
    """TrustAwareEndpoint with inherited trust computes higher effective
    signal than an endpoint with fresh trust."""
    # Inherited trust model trusts "A" at 0.9
    inherited_ep = TrustAwareEndpoint(
        endpoint_id="C_inherited", roots=[0], species=_make_species(),
        trust_model=TrustModel())
    inherited_ep.trust_model.trust_scores[("A", "herbivory")] = 0.9

    # Naive endpoint has initial trust (0.5)
    naive_ep = TrustAwareEndpoint(
        endpoint_id="C_naive", roots=[0], species=_make_species(),
        trust_model=TrustModel())

    # Simulate a field where "A" emits 0.5 herbivory
    from brick15_signal_field import SignalField
    from brick16_trust_and_cost import ProvenanceSignalField
    substrate = _make_minimal_substrate(1)
    field = ProvenanceSignalField(
        substrate, diffusion_rate=0.0, default_decay=0.0)
    field.add_from("A", 0, "herbivory", 0.5)

    # Sense: total = sum(conc * trust) * sensitivity
    inherited_sense = inherited_ep.sense(field, "herbivory")
    naive_sense = naive_ep.sense(field, "herbivory")

    # inherited: 0.5 * 0.9 * 1.0 = 0.45; naive: 0.5 * 0.5 * 1.0 = 0.25
    assert abs(inherited_sense - 0.45) < 1e-6
    assert abs(naive_sense - 0.25) < 1e-6
    assert inherited_sense > naive_sense + 0.15, \
        f"inherited {inherited_sense:.2f} not > naive {naive_sense:.2f}"
    print(f"  PASS inherited affects   inherited={inherited_sense:.2f}, "
          f"naive={naive_sense:.2f}")


def test_inherited_trust_decays():
    """Inherited trust decays via TrustModel.step() over time."""
    tm = TrustModel(decay_rate=0.1)
    tm.trust_scores[("A", "herbivory")] = 0.9
    for _ in range(50):
        tm.step(dt=1.0)
    trust = tm.trust("A", "herbivory")
    assert trust < 0.9, f"trust didn't decay: {trust}"
    assert trust > 0.5, f"overshot to {trust}"
    print(f"  PASS inherited decays    0.90 -> {trust:.3f} after 50 steps")


def test_child_trust_independent_of_parent():
    """After germination, child's TrustModel is independent of parent."""
    mem = _make_mem()
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(), {("A", "herbivory"): 0.85})
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)

    child_mem, child_ep = germinate_with_trust(
        spore, endpoint_id="C1", roots=[0], species=_make_species())

    # Modify child's trust
    child_ep.trust_model.trust_scores[("A", "herbivory")] = 0.99

    # Parent should be unaffected
    assert ep.trust_model.trust_scores[("A", "herbivory")] == 0.85
    # And spore shouldn't be affected either
    assert spore.trust_scores[("A", "herbivory")] == 0.85
    print(f"  PASS isolation           parent=0.85, child=0.99")


def test_multiple_trust_entries_preserved():
    """Multiple (sender, channel) pairs all preserved."""
    mem = _make_mem()
    scores = {
        ("A", "herbivory"): 0.9,
        ("A", "quorum"): 0.75,
        ("B", "herbivory"): 0.4,
        ("B", "cascade"): 0.6,
        ("C", "defense"): 0.85,
    }
    ep = _make_endpoint_with_trust("P1", [0], _make_species(), scores)
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)
    assert spore.trust_scores == scores

    new_tm = TrustModel()
    spore.apply_trust_to(new_tm)
    assert new_tm.trust_scores == scores
    print(f"  PASS all entries         {len(scores)} preserved")


def test_determinism():
    """Same setup → same spore state."""
    def run():
        mem = _make_mem()
        mem.directional_bias[:] = [0.1, 0.2, 0.3, 0.4, 0.5]
        ep = _make_endpoint_with_trust(
            "P1", [0], _make_species(),
            {("A", "herbivory"): 0.87, ("B", "herbivory"): 0.42})
        spore = ProtocolSpore.from_mem_and_endpoint(
            mem, ep, mutation_rate=0.0)
        return (
            np.round(spore.directional_bias, 6).tolist(),
            spore.trust_scores,
            spore.generation,
        )
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism         trust={r1[1]}")


def test_interface_consistent():
    """Expected methods on ProtocolSpore + helpers."""
    for fn in (serialize_trust_scores, apply_trust_scores,
                germinate_with_trust):
        assert callable(fn)
    spore = ProtocolSpore(
        species=None, directional_bias=[0, 0, 0, 0, 0],
        stress_priming=0.0, x=0, y=0, parent_id=0, generation=0,
        trust_scores={("A", "herbivory"): 0.5})
    for m in ("from_mem_and_endpoint", "apply_trust_to"):
        assert hasattr(spore, m) and callable(getattr(spore, m))
    assert isinstance(spore, Spore)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 30 — Protocol Serialization Validation")
    print("=" * 72)
    test_serialize_trust_scores()
    test_apply_trust_scores()
    test_protocol_spore_from_mem_and_endpoint()
    test_protocol_spore_requires_energy()
    test_protocol_spore_costs_energy()
    test_apply_trust_to_fresh_model()
    test_apply_trust_overwrites()
    test_germinate_with_trust()
    test_germinate_non_protocol_spore()
    test_inherited_trust_affects_effective_signal()
    test_inherited_trust_decays()
    test_child_trust_independent_of_parent()
    test_multiple_trust_entries_preserved()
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
    Left:  trust_scores serialization — parent vs child (identical)
    Right: inherited trust effect on trade — parent's reputation
           affects child's trade rate
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: trust inheritance bar chart
    ax = axes[0]
    mem = _make_mem()
    parent_scores = {("A", "herbivory"): 0.9, ("A", "quorum"): 0.75,
                     ("B", "herbivory"): 0.4, ("B", "cascade"): 0.6}
    ep = _make_endpoint_with_trust(
        "P1", [0], _make_species(), parent_scores)
    spore = ProtocolSpore.from_mem_and_endpoint(
        mem, ep, mutation_rate=0.0)
    child_mem, child_ep = germinate_with_trust(
        spore, endpoint_id="C1", roots=[0], species=_make_species())

    keys = list(parent_scores.keys())
    labels = [f"{s}\n{c}" for s, c in keys]
    parent_vals = [parent_scores[k] for k in keys]
    child_vals = [child_ep.trust_model.trust_scores.get(k, 0.0)
                  for k in keys]

    x = np.arange(len(keys))
    w = 0.35
    ax.bar(x - w / 2, parent_vals, w, label="parent", color="steelblue",
           edgecolor="k")
    ax.bar(x + w / 2, child_vals, w, label="child (from spore)",
           color="darkorange", edgecolor="k")
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("trust score")
    ax.set_title("Reputation inheritance:\nparent's trust scores → child")
    ax.legend(fontsize=9); ax.grid(alpha=0.3, axis="y")

    # Panel 2: child trades faster than naive (via inherited trust)
    ax2 = axes[1]
    # Simulate: two children, one with inherited trust, one naive
    # Both receive "A" signal; inherited child responds faster
    # Use trust-weighted effective signal as the metric
    from brick16_trust_and_cost import ProvenanceSignalField
    substrate = _make_minimal_substrate(1)

    field_inherited = ProvenanceSignalField(
        substrate, diffusion_rate=0.0, default_decay=0.0)
    field_inherited.add_from("A", 0, "herbivory", 0.5)

    field_naive = ProvenanceSignalField(
        substrate, diffusion_rate=0.0, default_decay=0.0)
    field_naive.add_from("A", 0, "herbivory", 0.5)

    # Inherited child trusts A at 0.9
    inherited_ep = TrustAwareEndpoint(
        endpoint_id="C_inherited", roots=[0], species=_make_species(),
        trust_model=TrustModel())
    inherited_ep.trust_model.trust_scores[("A", "herbivory")] = 0.9

    # Naive child has initial trust
    naive_ep = TrustAwareEndpoint(
        endpoint_id="C_naive", roots=[0], species=_make_species(),
        trust_model=TrustModel())

    inherited_sense = inherited_ep.sense(field_inherited, "herbivory")
    naive_sense = naive_ep.sense(field_naive, "herbivory")

    bars = ax2.bar(["inherited\ntrust", "naive\ntrust"],
                    [inherited_sense, naive_sense],
                    color=["darkorange", "steelblue"],
                    edgecolor="k")
    for bar, val in zip(bars, [inherited_sense, naive_sense]):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.01,
                  f"{val:.2f}", ha="center", fontsize=10)
    ax2.set_ylabel("effective signal sensed")
    ax2.set_title("Inherited trust → stronger response\n"
                   f"(inherited {inherited_sense:.2f} > naive {naive_sense:.2f})")
    ax2.grid(alpha=0.3, axis="y")
    ax2.set_ylim(0, 0.6)

    plt.suptitle("Brick 30 — Protocol Serialization (Trust Inheritance)",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
