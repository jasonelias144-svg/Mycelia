"""
brick22_damage_quorum.py
========================
Brick 22 — closes the extension cycle.

Does substrate damage break collective defense?

Setup: two clusters of endpoints — tomatoes (fast quorum) and pines
(slow quorum) — separated by a bridge edge in the substrate tree.
Signal from a tomato triggers a tomato quorum, which emits a cascade
that propagates to the pines and lowers their quorum threshold.

  - Intact bridge:    cascade reaches pines -> pines fire.
  - Broken bridge:    cascade blocked      -> pines never fire.
  - Broken bridge + cross-edge loop:      cascade reroutes -> pines fire.

This is the culminating cross-brick test:
  Brick 13 (edge damage)
  -> Brick 15 (signal field loses edges)
  -> Brick 21 (cascade path cut)
  -> Brick 18 (collective response fails)

Dependency: brick13, brick14..brick21.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick11_anastomosis import AnastomosisTransportLayer
from brick13_length_thickness_damage import EdgeDamageExperiment
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint,
)
from brick18_collective_response import _mini_substrate
from brick19_multispecies_quorum import _make_species
from brick21_quorum_amplification import (
    AmplificationQuorumSensor, run_amplified_quorum_scenario,
)


# ============================================================
# Test substrate helpers
# ============================================================

class _ClusterForager:
    """Minimal forager-like wrapper.  Has .mycelium (agents, tree)
    and .transport (edges, conductance, cross_edges)."""

    def __init__(self, mycelium, transport):
        self.mycelium = mycelium
        self.transport = transport


def _build_cluster_substrate(n_tomato=3, n_pine=4,
                              has_bridge=True, has_loop=False):
    """Chain substrate: tomato cluster (0..n_tomato-1) followed by
    pine cluster (n_tomato..n_tomato+n_pine-1).

    has_bridge=False: remove tree edge between clusters
    has_loop=True:    add cross-edge bypassing the bridge
    """
    n = n_tomato + n_pine
    my, _ = _mini_substrate(n)
    if not has_bridge:
        my.tree[n_tomato] = None    # break bridge

    tr = AnastomosisTransportLayer(
        my, anastomosis_radius=0.001,   # no auto-formation
        conductance_min=0.0, conductance_max=100.0,
        diffusion_rate=0.5, loss=0.0, max_per_step=0.5,
        enable_stress_signal=False)

    # Initialize conductance on all edges
    for p, c in tr._edges():
        tr.conductance[frozenset((p, c))] = 1.0

    if has_loop:
        # Cross-edge: last tomato -> second-to-first pine
        cross = frozenset((n_tomato - 1, n_tomato + 1))
        tr.cross_edges.add(cross)
        tr.conductance[cross] = 1.0

    return _ClusterForager(my, tr), my


def _setup_cluster_scenario(n_tomato=3, n_pine=4,
                              has_bridge=True, has_loop=False,
                              diffusion_rate=0.5):
    """Build substrate + signal field + tomato & pine endpoints."""
    forager, my = _build_cluster_substrate(
        n_tomato=n_tomato, n_pine=n_pine,
        has_bridge=has_bridge, has_loop=has_loop)

    field = ProvenanceSignalField(
        forager, diffusion_rate=diffusion_rate, default_decay=0.0)

    tomatoes = []
    for i in range(n_tomato):
        ep = TrustAwareEndpoint(
            f"T{i}", [i], _make_species("tomato"),
            trust_model=TrustModel())
        ep.attach(forager)
        tomatoes.append(ep)

    pines = []
    for j in range(n_pine):
        ep = TrustAwareEndpoint(
            f"P{j}", [n_tomato + j], _make_species("pine"),
            trust_model=TrustModel())
        ep.attach(forager)
        pines.append(ep)

    endpoints = tomatoes + pines
    return forager, field, tomatoes, pines, endpoints


def _run_scenario(n_tomato=3, n_pine=4, has_bridge=True,
                  has_loop=False, break_bridge=False,
                  n_steps=30, signal_threshold=0.01):
    """Run scenario; optionally break bridge via Brick 13 before trigger."""
    forager, field, tomatoes, pines, endpoints = _setup_cluster_scenario(
        n_tomato=n_tomato, n_pine=n_pine,
        has_bridge=has_bridge, has_loop=has_loop)

    if break_bridge:
        exp = EdgeDamageExperiment(forager, field)
        exp.break_edge(n_tomato - 1, n_tomato)

    sensor = AmplificationQuorumSensor(
        amplification_boost=0.3,
        signal_threshold=signal_threshold,
        cascade_enabled=True,
        cascade_threshold_factor=0.7,
        cascade_duration=25)

    result = run_amplified_quorum_scenario(
        forager, field, endpoints, tomatoes[0],
        "herbivory", 0.5,
        trigger_step=1, n_steps=n_steps, quorum_sensor=sensor)

    return forager, field, tomatoes, pines, result


def _species_events(result, species_name):
    return [e for e in result["quorum_events"]
            if e["species"] == species_name]


def _quorum_time(result, species_name):
    events = _species_events(result, species_name)
    return events[0]["step"] if events else None


# ============================================================
# Validation Tests
# ============================================================

def test_control_both_fire():
    """No damage: tomato fires (fast), pine fires (via cascade)."""
    _, _, _, _, result = _run_scenario(has_bridge=True, break_bridge=False)
    tomato_events = _species_events(result, "tomato")
    pine_events = _species_events(result, "pine")
    assert tomato_events, "tomato didn't fire"
    assert pine_events, f"pine didn't fire: {result['quorum_events']}"
    print(f"  PASS control both fire    tomato@{tomato_events[0]['step']}, "
          f"pine@{pine_events[0]['step']}")


def test_damage_blocks_pine_quorum():
    """Bridge broken: tomato fires locally, pine never fires."""
    _, _, _, _, result = _run_scenario(
        has_bridge=True, has_loop=False, break_bridge=True)
    tomato_events = _species_events(result, "tomato")
    pine_events = _species_events(result, "pine")
    assert tomato_events, "tomato should still fire internally"
    assert len(pine_events) == 0, \
        f"pine fired despite broken bridge: {pine_events}"
    print(f"  PASS damage blocks pine   tomato@{tomato_events[0]['step']}, "
          f"pine events=0")


def test_loop_restores_pine_quorum():
    """Bridge broken + loop: cascade reroutes, pine fires."""
    _, _, _, _, result = _run_scenario(
        has_bridge=True, has_loop=True, break_bridge=True)
    tomato_events = _species_events(result, "tomato")
    pine_events = _species_events(result, "pine")
    assert tomato_events, "tomato didn't fire"
    assert pine_events, \
        f"loop failed to restore pine fire: {result['quorum_events']}"
    print(f"  PASS loop restores pine   tomato@{tomato_events[0]['step']}, "
          f"pine@{pine_events[0]['step']}")


def test_damage_doesnt_affect_tomato():
    """Bridge broken, but tomato cluster intact — tomato still fires."""
    _, _, _, _, result = _run_scenario(break_bridge=True)
    tomato_events = _species_events(result, "tomato")
    assert tomato_events, "tomato fire should be unaffected by bridge break"
    print(f"  PASS tomato unaffected    tomato@{tomato_events[0]['step']}")


def test_cascade_blocked_at_pine_root():
    """Bridge broken: cascade signal never reaches pine's root."""
    forager, field, tomatoes, pines, result = _run_scenario(
        has_bridge=True, break_bridge=True)
    # Check final cascade concentration at pine root (agent n_tomato)
    cascade_at_pine = max(field.get(r, "cascade")
                          for ep in pines for r in ep.roots)
    assert cascade_at_pine == 0.0, \
        f"cascade reached pine despite broken bridge: {cascade_at_pine}"
    print(f"  PASS cascade blocked      max cascade at pine = "
          f"{cascade_at_pine:.4f}")


def test_cascade_reaches_via_loop():
    """With loop, cascade does reach pine's root."""
    forager, field, tomatoes, pines, result = _run_scenario(
        has_bridge=True, has_loop=True, break_bridge=True)
    cascade_at_pine = max(field.get(r, "cascade")
                          for ep in pines for r in ep.roots)
    assert cascade_at_pine > 0.01, \
        f"cascade didn't reach pine via loop: {cascade_at_pine}"
    print(f"  PASS cascade via loop     max cascade at pine = "
          f"{cascade_at_pine:.4f}")


def test_partition_detected():
    """After bridge break, connected_component shows partition."""
    forager, field, tomatoes, pines, _ = _setup_cluster_scenario(
        has_bridge=True)
    exp = EdgeDamageExperiment(forager, field)
    before = exp.connected_component(root_id=0)
    assert len(before) == 7, f"expected 7 connected: {before}"

    exp.break_edge(2, 3)   # break bridge for 3 tomato / 4 pine setup
    after = exp.connected_component(root_id=0)
    assert len(after) == 3, \
        f"expected 3 in tomato component after bridge break: {after}"
    print(f"  PASS partition detected   before={len(before)} after={len(after)}")


def test_pine_quorum_delayed_or_prevented_by_damage():
    """Quantify: without damage pine fires; with damage pine doesn't."""
    _, _, _, _, result_intact = _run_scenario(break_bridge=False)
    _, _, _, _, result_damaged = _run_scenario(break_bridge=True)
    t_intact = _quorum_time(result_intact, "pine")
    t_damaged = _quorum_time(result_damaged, "pine")
    assert t_intact is not None, "pine didn't fire intact"
    assert t_damaged is None or t_damaged > t_intact, \
        f"damage didn't delay pine: intact@{t_intact}, damaged@{t_damaged}"
    print(f"  PASS timing comparison    intact@{t_intact}, "
          f"damaged@{t_damaged}")


def test_backward_compat_no_damage():
    """No damage + no loop: behaves like Brick 21 baseline."""
    _, _, _, _, result = _run_scenario(has_bridge=True, break_bridge=False)
    assert len(_species_events(result, "tomato")) >= 1
    assert len(_species_events(result, "pine")) >= 1
    print("  PASS backward compat      both species fire as in Brick 21")


def test_determinism():
    """Same scenario twice -> identical outcomes."""
    r1 = _run_scenario(break_bridge=True)[4]
    r2 = _run_scenario(break_bridge=True)[4]
    ev1 = tuple((e["species"], e["step"]) for e in r1["quorum_events"])
    ev2 = tuple((e["species"], e["step"]) for e in r2["quorum_events"])
    assert ev1 == ev2, f"nondeterministic: {ev1} vs {ev2}"
    print(f"  PASS determinism          events={ev1}")


def test_interface_consistent():
    """Helper functions and helpers expose expected interface."""
    forager, field, tomatoes, pines, endpoints = _setup_cluster_scenario(
        has_bridge=True)
    assert hasattr(forager, "mycelium") and hasattr(forager, "transport")
    assert len(tomatoes) == 3 and len(pines) == 4
    exp = EdgeDamageExperiment(forager, field)
    for m in ("break_edge", "connected_component"):
        assert hasattr(exp, m) and callable(getattr(exp, m))
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 22 — Damage + Quorum Validation")
    print("=" * 72)
    test_control_both_fire()
    test_damage_blocks_pine_quorum()
    test_loop_restores_pine_quorum()
    test_damage_doesnt_affect_tomato()
    test_cascade_blocked_at_pine_root()
    test_cascade_reaches_via_loop()
    test_partition_detected()
    test_pine_quorum_delayed_or_prevented_by_damage()
    test_backward_compat_no_damage()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def _mean_species_defense(result, eps):
    n = len(result["defense_history"][eps[0].id])
    return [float(np.mean([result["defense_history"][ep.id][t]
                            for ep in eps]))
            for t in range(n)]


def demo():
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))

    for ax, (label, has_bridge, has_loop, break_bridge, color) in zip(
        axes,
        [
            ("Intact bridge (control)", True, False, False, "seagreen"),
            ("Broken bridge", True, False, True, "firebrick"),
            ("Broken bridge + loop", True, True, True, "darkorange"),
        ]
    ):
        forager, field, tomatoes, pines, result = _run_scenario(
            has_bridge=has_bridge, has_loop=has_loop,
            break_bridge=break_bridge)

        xs = list(range(len(result["defense_history"][tomatoes[0].id])))
        ax.plot(xs, _mean_species_defense(result, tomatoes),
                lw=2, color="darkorange", label="tomato defense")
        ax.plot(xs, _mean_species_defense(result, pines),
                lw=2, color="seagreen", label="pine defense")

        for ev in result["quorum_events"]:
            c = "darkorange" if ev["species"] == "tomato" else "seagreen"
            ax.axvline(ev["step"], color=c, ls="--", alpha=0.5)

        ax.set_xlabel("step")
        ax.set_ylabel("mean defense readiness")
        ax.set_title(f"{label}\nevents: " +
                     ", ".join(f"{e['species']}@{e['step']}"
                               for e in result["quorum_events"]))
        ax.legend(fontsize=9)
        ax.grid(alpha=0.3)
        ax.set_ylim(-0.02, 0.55)

    plt.suptitle("Brick 22 — Substrate damage blocks collective defense\n"
                 "(loops restore it)",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
