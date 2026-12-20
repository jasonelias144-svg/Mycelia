"""
brick14_endpoint_agent.py
=========================
Brick 14 of the artificial mycelial network architecture.

Opens the protocol cycle (Bricks 14-18) by introducing the
*principal*: PlantEndpoint.  The mycelium from Bricks 1-13 becomes
the *medium* rather than the *agent*.

Three things in this brick:

  1. SignalRegisters — a side table of per-agent signal concentrations.
     The substrate (agent, tree, conductance, cross_edges) is not
     modified.  Brick 15 will add propagation between registers.

  2. Species — a species profile: channel sensitivities, per-unit
     emission costs, defense threshold.  Different species interpret
     the same signal differently (semantic neutrality of the medium).

  3. PlantEndpoint — attaches to one or more root interfaces (agent
     IDs in the substrate), maintains its own internal state
     (carbon_reserve, nitrogen_reserve, defense_readiness), and
     can emit/sense/receive.

Semantic neutrality: an emitted value is just a number.  Species
multiplies it by their own sensitivity on the way in.  Meaning is
receiver-side — the medium never interprets.

Costly signaling: emitting drains carbon_reserve proportional to
amount * species.emission_cost[channel].  This is the substrate for
Brick 16's trust model (an expensive signal is more credible).

Dependency: brick1..brick7 (substrate, for demo & integration tests).
"""

import numpy as np
import matplotlib.pyplot as plt
from dataclasses import dataclass, field
from typing import Dict, Tuple, List


# ============================================================
# Signal registers (the local medium)
# ============================================================

class SignalRegisters:
    """Per-agent signal concentrations.  Side table — no substrate
    state is modified.  Cross-node propagation is Brick 15's job;
    here signals live only at the agent they were emitted at."""

    def __init__(self, decay_rate=0.0):
        self.decay_rate = float(decay_rate)
        self._data: Dict[int, Dict[str, float]] = {}

    def get(self, agent_id, channel):
        return self._data.get(agent_id, {}).get(channel, 0.0)

    def add(self, agent_id, channel, delta):
        if delta == 0:
            return
        d = self._data.setdefault(agent_id, {})
        new_val = d.get(channel, 0.0) + delta
        if new_val <= 0.0:
            if channel in d:
                del d[channel]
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

    def step(self, dt=1.0):
        if self.decay_rate <= 0:
            return
        factor = 1.0 - self.decay_rate * dt
        for aid in list(self._data.keys()):
            d = self._data[aid]
            for ch in list(d.keys()):
                d[ch] *= factor
                if d[ch] < 1e-9:
                    del d[ch]
            if not d:
                del self._data[aid]


# ============================================================
# Species
# ============================================================

@dataclass
class Species:
    """A species profile.  All sensitivities/costs are channel-keyed."""
    name: str
    defense_sensitivity: Dict[str, float] = field(default_factory=dict)
    emission_cost: Dict[str, float] = field(default_factory=dict)
    preferred_trade: Tuple[str, str] = ("carbon", "nitrogen")
    defense_threshold: float = 0.5
    defense_decay: float = 0.01


SPECIES_LIBRARY = {
    "tomato": Species(
        name="tomato",
        defense_sensitivity={"herbivory": 1.0, "defense": 0.8, "quorum": 0.5},
        emission_cost={"herbivory": 0.30, "defense": 0.40, "quorum": 0.20},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.30,
    ),
    "bean": Species(
        name="bean",
        defense_sensitivity={"herbivory": 0.6, "defense": 0.5, "quorum": 0.7},
        emission_cost={"herbivory": 0.25, "defense": 0.30, "quorum": 0.15},
        preferred_trade=("nitrogen", "carbon"),
        defense_threshold=0.40,
    ),
    "fern": Species(
        name="fern",
        defense_sensitivity={"herbivory": 0.2, "defense": 0.3, "quorum": 0.6},
        emission_cost={"herbivory": 0.20, "defense": 0.25, "quorum": 0.10},
        preferred_trade=("carbon", "carbon"),
        defense_threshold=0.50,
    ),
    "pine": Species(
        name="pine",
        defense_sensitivity={"herbivory": 0.8, "defense": 1.0, "quorum": 0.3},
        emission_cost={"herbivory": 0.50, "defense": 0.60, "quorum": 0.40},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.20,
    ),
}


# ============================================================
# PlantEndpoint
# ============================================================

class PlantEndpoint:
    """A principal attached to the substrate via root interfaces.

    root_interfaces: list of agent IDs in the substrate.  At least one
    required.  Signals emitted by this endpoint are split evenly across
    its roots (a real plant sends signal through all root tips).
    """

    def __init__(self, endpoint_id, root_interfaces, species,
                 carbon_reserve=10.0, nitrogen_reserve=5.0,
                 defense_readiness=0.0):
        if not root_interfaces:
            raise ValueError("root_interfaces must be non-empty")
        if isinstance(species, str):
            if species not in SPECIES_LIBRARY:
                raise ValueError(f"unknown species: {species}")
            species = SPECIES_LIBRARY[species]
        self.id = endpoint_id
        self.roots = list(root_interfaces)
        self.species = species
        self.carbon_reserve = float(carbon_reserve)
        self.nitrogen_reserve = float(nitrogen_reserve)
        self.defense_readiness = float(defense_readiness)

        self._substrate = None
        self.emitted_history: List[Tuple[str, float, float]] = []
        self.sensed_history: List[Tuple[str, float]] = []
        self.received_history: List[Tuple[str, float]] = []

    # --------------------------------------------------------
    # Attachment (validation only — no substrate modification)
    # --------------------------------------------------------
    def attach(self, substrate):
        live = self._live_agent_ids(substrate)
        missing = [r for r in self.roots if r not in live]
        if missing:
            raise ValueError(f"root interfaces not live: {missing}")
        self._substrate = substrate
        return self

    def is_attached(self, substrate=None):
        if substrate is None:
            return self._substrate is not None
        return all(r in self._live_agent_ids(substrate) for r in self.roots)

    @staticmethod
    def _live_agent_ids(substrate):
        if hasattr(substrate, "mycelium"):
            return {a.agent_id for a in substrate.mycelium.agents}
        return {a.agent_id for a in substrate.agents}

    # --------------------------------------------------------
    # Emission (costly)
    # --------------------------------------------------------
    def emit(self, registers: SignalRegisters, channel, amount):
        """Emit `amount` of `channel`.  Costs amount * species.emission_cost[channel]
        from carbon_reserve.  Returns True if emitted, False if unaffordable."""
        if amount <= 0:
            return True
        cost_per_unit = self.species.emission_cost.get(channel, 0.5)
        total_cost = amount * cost_per_unit
        if total_cost > self.carbon_reserve:
            return False
        self.carbon_reserve -= total_cost
        per_root = amount / len(self.roots)
        for r in self.roots:
            registers.add(r, channel, per_root)
        self.emitted_history.append((channel, amount, total_cost))
        return True

    # --------------------------------------------------------
    # Sensing and reception
    # --------------------------------------------------------
    def sense(self, registers: SignalRegisters, channel):
        """Read signal concentration at roots, mean across roots,
        multiplied by species sensitivity."""
        values = [registers.get(r, channel) for r in self.roots]
        raw = sum(values) / len(values)
        sensitivity = self.species.defense_sensitivity.get(channel, 1.0)
        sensed = raw * sensitivity
        if sensed > 0:
            self.sensed_history.append((channel, sensed))
        return sensed

    def receive(self, registers: SignalRegisters, channel):
        """Sense then, if above species threshold, raise defense readiness."""
        sensed = self.sense(registers, channel)
        if sensed >= self.species.defense_threshold:
            self.defense_readiness = min(
                1.0, self.defense_readiness + sensed * 0.5)
            self.received_history.append((channel, sensed))
        return sensed

    # --------------------------------------------------------
    # Time
    # --------------------------------------------------------
    def step(self, dt=1.0):
        """Decay defense readiness over time."""
        self.defense_readiness = max(
            0.0,
            self.defense_readiness - self.species.defense_decay * dt)


# ============================================================
# Test helpers
# ============================================================

def _mini_substrate(n_agents=3):
    """Chain of n agents (IDs 0..n-1), immobile.  Minimal substrate."""
    from brick1_hyphal_agent import HyphalAgent
    from brick2_viability_regulator import ViabilityRegulator
    from brick3_structural_memory import StructuralMemory
    from brick4_branching_controller import Mycelium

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


# ============================================================
# Validation Tests
# ============================================================

def test_endpoint_attaches():
    """Valid roots → attach succeeds; is_attached True."""
    my = _mini_substrate(3)
    ep = PlantEndpoint(0, [1], "tomato").attach(my)
    assert ep.is_attached(my)
    print("  PASS endpoint attaches")


def test_attach_missing_roots():
    """Attachment with non-live root raises."""
    my = _mini_substrate(2)
    ep = PlantEndpoint(0, [99], "tomato")
    try:
        ep.attach(my)
        assert False, "should have raised"
    except ValueError:
        pass
    print("  PASS missing roots rejected")


def test_empty_roots_rejected():
    """Empty root_interfaces rejected at construction."""
    try:
        PlantEndpoint(0, [], "tomato")
        assert False, "should have raised"
    except ValueError:
        pass
    print("  PASS empty roots rejected")


def test_invalid_species_rejected():
    """Unknown species string rejected."""
    try:
        PlantEndpoint(0, [0], "cactus")
        assert False, "should have raised"
    except ValueError:
        pass
    print("  PASS invalid species rejected")


def test_local_emit_and_sense():
    """Single endpoint: emit → sense reads back the value."""
    my = _mini_substrate(1)
    registers = SignalRegisters()
    ep = PlantEndpoint(0, [0], "tomato").attach(my)
    ep.emit(registers, "herbivory", 0.5)
    sensed = ep.sense(registers, "herbivory")
    assert abs(sensed - 0.5) < 1e-9, f"sensed={sensed}"
    print(f"  PASS local emit/sense    sensed={sensed:.3f}")


def test_two_endpoints_sharing_root_communicate():
    """Two endpoints sharing a root see each other's emissions."""
    my = _mini_substrate(3)
    registers = SignalRegisters()
    emitter = PlantEndpoint(0, [1], "tomato").attach(my)
    receiver = PlantEndpoint(1, [1], "tomato").attach(my)
    emitter.emit(registers, "herbivory", 0.6)
    sensed = receiver.sense(registers, "herbivory")
    assert abs(sensed - 0.6) < 1e-9, f"sensed={sensed}"
    print(f"  PASS shared root comm    sensed={sensed:.3f}")


def test_different_roots_do_not_communicate():
    """Endpoints at different roots are isolated in Brick 14 —
    cross-node propagation is Brick 15's job."""
    my = _mini_substrate(3)
    registers = SignalRegisters()
    emitter = PlantEndpoint(0, [0], "tomato").attach(my)
    receiver = PlantEndpoint(1, [2], "tomato").attach(my)
    emitter.emit(registers, "herbivory", 0.6)
    sensed = receiver.sense(registers, "herbivory")
    assert sensed == 0.0, f"unexpected cross-node signal: {sensed}"
    print("  PASS different roots isolated  sensed=0.000")


def test_species_specific_response():
    """Same signal, different sensitivity → different sensed."""
    my = _mini_substrate(2)
    registers = SignalRegisters()
    tomato = PlantEndpoint(0, [0], "tomato").attach(my)
    fern = PlantEndpoint(1, [0], "fern").attach(my)
    tomato.emit(registers, "herbivory", 0.5)
    t_sensed = tomato.sense(registers, "herbivory")   # 0.5 * 1.0
    f_sensed = fern.sense(registers, "herbivory")     # 0.5 * 0.2
    assert abs(t_sensed - 0.5) < 1e-9
    assert abs(f_sensed - 0.1) < 1e-9
    print(f"  PASS species response    tomato={t_sensed:.2f}, fern={f_sensed:.2f}")


def test_costly_emit():
    """Emission deducts carbon_reserve by amount * cost_per_unit."""
    my = _mini_substrate(1)
    registers = SignalRegisters()
    ep = PlantEndpoint(0, [0], "tomato",
                       carbon_reserve=5.0).attach(my)
    initial = ep.carbon_reserve
    ep.emit(registers, "herbivory", 2.0)    # cost = 2.0 * 0.30 = 0.60
    assert abs(ep.carbon_reserve - (initial - 0.6)) < 1e-9, \
        f"carbon={ep.carbon_reserve}"
    print(f"  PASS costly emit         {initial:.1f} -> {ep.carbon_reserve:.2f}")


def test_cannot_afford():
    """Unaffordable emission returns False, no state change."""
    my = _mini_substrate(1)
    registers = SignalRegisters()
    ep = PlantEndpoint(0, [0], "tomato",
                       carbon_reserve=0.1).attach(my)
    success = ep.emit(registers, "herbivory", 2.0)   # cost 0.6 > 0.1
    assert not success
    assert ep.carbon_reserve == 0.1
    assert registers.get(0, "herbivory") == 0.0
    print("  PASS cannot afford        clean rejection")


def test_defense_readiness_increases():
    """receiving above threshold raises defense readiness."""
    my = _mini_substrate(2)
    registers = SignalRegisters()
    ep = PlantEndpoint(0, [1], "tomato",
                       defense_readiness=0.0).attach(my)
    registers.add(1, "herbivory", 0.8)   # sensed = 0.8*1.0 = 0.8 >= 0.3
    ep.receive(registers, "herbivory")
    # readiness = 0.0 + 0.8 * 0.5 = 0.4
    assert abs(ep.defense_readiness - 0.4) < 1e-9, \
        f"readiness={ep.defense_readiness}"
    print(f"  PASS defense readiness   {ep.defense_readiness:.2f}")


def test_below_threshold_no_response():
    """Sensed value below species threshold → readiness unchanged."""
    my = _mini_substrate(1)
    registers = SignalRegisters()
    ep = PlantEndpoint(0, [0], "tomato",
                       defense_readiness=0.0).attach(my)
    registers.add(0, "herbivory", 0.1)   # 0.1 < threshold 0.3
    ep.receive(registers, "herbivory")
    assert ep.defense_readiness == 0.0
    print("  PASS below threshold     no response")


def test_sense_averages_across_roots():
    """Multi-root endpoint: sensed = mean across roots."""
    my = _mini_substrate(3)
    registers = SignalRegisters()
    ep = PlantEndpoint(0, [0, 1, 2], "tomato").attach(my)
    registers.add(0, "herbivory", 0.6)
    registers.add(1, "herbivory", 0.3)
    # channel at 2 is absent -> 0.0
    sensed = ep.sense(registers, "herbivory")   # (0.6+0.3+0)/3 = 0.3
    assert abs(sensed - 0.3) < 1e-9, f"sensed={sensed}"
    print(f"  PASS sense averages      {sensed:.3f}")


def test_signal_decay():
    """SignalRegisters.step decays concentration."""
    registers = SignalRegisters(decay_rate=0.1)
    registers.add(1, "herbivory", 1.0)
    for _ in range(10):
        registers.step(dt=1.0)
    val = registers.get(1, "herbivory")
    assert 0.25 < val < 0.5, f"unexpected decayed value {val:.3f}"
    print(f"  PASS signal decay        1.0 -> {val:.3f}")


def test_defense_decay():
    """Endpoint.step decays defense readiness."""
    ep = PlantEndpoint(0, [0], "tomato", defense_readiness=0.5)
    for _ in range(10):
        ep.step(dt=1.0)
    # 0.5 - 10*0.01 = 0.4
    assert abs(ep.defense_readiness - 0.4) < 1e-9, \
        f"readiness={ep.defense_readiness}"
    print(f"  PASS defense decay       0.5 -> {ep.defense_readiness:.3f}")


def test_substrate_unchanged():
    """Brick 14 doesn't touch the substrate — it's purely additive."""
    my = _mini_substrate(3)
    agents_before = list(my.agents)
    tree_before = dict(my.tree)

    registers = SignalRegisters()
    ep = PlantEndpoint(0, [1], "tomato").attach(my)
    ep.emit(registers, "herbivory", 0.5)

    assert my.agents == agents_before
    assert my.tree == tree_before
    print("  PASS substrate unchanged")


def test_interface_consistent():
    """Expected methods present."""
    ep = PlantEndpoint(0, [1], "tomato")
    for m in ("attach", "is_attached", "emit", "sense", "receive", "step"):
        assert hasattr(ep, m) and callable(getattr(ep, m)), f"missing {m}"
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 14 — Endpoint Agent Validation")
    print("=" * 72)
    test_endpoint_attaches()
    test_attach_missing_roots()
    test_empty_roots_rejected()
    test_invalid_species_rejected()
    test_local_emit_and_sense()
    test_two_endpoints_sharing_root_communicate()
    test_different_roots_do_not_communicate()
    test_species_specific_response()
    test_costly_emit()
    test_cannot_afford()
    test_defense_readiness_increases()
    test_below_threshold_no_response()
    test_sense_averages_across_roots()
    test_signal_decay()
    test_defense_decay()
    test_substrate_unchanged()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Attach 4 endpoints to a small substrate (2 sharing a root,
    2 at other roots).  One emits herbivory signal.  Show that
    shared-root endpoints respond, distant ones don't (Brick 14
    boundary), and species differ in response."""
    my = _mini_substrate(5)
    registers = SignalRegisters(decay_rate=0.05)

    emitters = [
        PlantEndpoint("tomato_a", [2], "tomato").attach(my),
        PlantEndpoint("tomato_b", [2], "tomato").attach(my),
        PlantEndpoint("fern_c",   [2], "fern").attach(my),
        PlantEndpoint("pine_d",   [4], "pine").attach(my),
    ]

    # Trigger: tomato_a emits herbivory
    tomato_a, tomato_b, fern_c, pine_d = emitters
    tomato_a.emit(registers, "herbivory", 0.8)

    # Let everything sense and receive
    sensed = {}
    for ep in emitters:
        sensed[ep.id] = ep.receive(registers, "herbivory")

    # Show results as a bar chart
    fig, ax = plt.subplots(figsize=(9, 5))
    ids = [ep.id for ep in emitters]
    vals = [sensed[i] for i in ids]
    colors = ["darkorange" if ep.species.name == "tomato"
              else "seagreen" if ep.species.name == "fern"
              else "firebrick"
              for ep in emitters]
    bars = ax.bar(ids, vals, color=colors, alpha=0.85, edgecolor="k")
    ax.set_ylabel("sensed herbivory signal")
    ax.set_title(
        "Brick 14 — endpoints sense the signal\n"
        "(tomato_a & tomato_b & fern_c share root 2; pine_d at root 4)")
    for bar, ep in zip(bars, emitters):
        ax.text(bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.01,
                f"defense\n{ep.defense_readiness:.2f}",
                ha="center", fontsize=8)
    ax.set_ylim(0, max(vals) * 1.3 if max(vals) > 0 else 1.0)
    plt.tight_layout()
    plt.show()

    # Print text summary
    print("\n" + "=" * 72)
    print(" Brick 14 — Demo output")
    print("=" * 72)
    print(f"  tomato_a emits herbivory 0.8 (cost = {0.8*0.3:.2f})")
    print(f"  tomato_a carbon: {tomato_a.carbon_reserve:.2f}")
    print(f"  tomato_b carbon: {tomato_b.carbon_reserve:.2f}")
    print()
    for ep in emitters:
        print(f"  {ep.id:12s}  species={ep.species.name:8s}  "
              f"sensed={sensed[ep.id]:.3f}  "
              f"defense_readiness={ep.defense_readiness:.2f}")
    print("=" * 72)


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
