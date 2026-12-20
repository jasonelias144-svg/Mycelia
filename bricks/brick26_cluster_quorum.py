"""
brick26_cluster_quorum.py
=========================
Brick 26 — Cluster-level quorum.

Extends Brick 21 with cluster-aware counting.  A cluster counts as
ONE quorum voice (weighted by cluster trust), not N individual voices.

Mechanism:
  - ClusterAwareQuorumSensor groups observations by cluster_id
  - Each cluster contributes 1 weight to quorum total
  - Requires BOTH:
      total_weight >= species_threshold
      n_distinct_clusters >= min_distinct_clusters (default 2)

Emergent: clustering REDUCES effective quorum contribution.
  3 isolated tomatoes -> 3 clusters -> fires at threshold 2
  1 cluster of 3 tomatoes -> 1 cluster -> doesn't fire

The Lord of the Rings point, sharpened:
  A single Ent sensing a threat fires alone only if min_distinct=1.
  Having 3 branches of one Ent sense fire is ONE Ent sensing, not 3.

Dependency: brick14..brick25.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import Species
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint,
)
from brick18_collective_response import (
    ProtocolMetrics, _compute_endpoint_positions, _mini_substrate,
)
from brick19_multispecies_quorum import _make_species
from brick21_quorum_amplification import (
    AmplificationQuorumSensor, compute_partner_weight,
    run_amplified_quorum_scenario,
)
from brick23_equipotential_clusters import EquipotentialSubstrate


# ============================================================
# Brick 26: ClusterAwareQuorumSensor
# ============================================================

class ClusterAwareQuorumSensor(AmplificationQuorumSensor):
    """Quorum that counts clusters as quorum voices.

    Each cluster contributes ONE weight value to the quorum total.
    The threshold is applied to the sum of cluster weights; a
    separate min_distinct_clusters requirement enforces spatial
    distribution.
    """

    def __init__(self, *, cluster_provider=None,
                 min_distinct_clusters=2, **kwargs):
        super().__init__(**kwargs)
        self.cluster_provider = cluster_provider
        self.min_distinct_clusters = int(min_distinct_clusters)

    # --------------------------------------------------------
    # Cluster ID for an observing endpoint
    # --------------------------------------------------------
    def _observer_cluster_id(self, endpoint):
        """Return cluster_id if endpoint's roots are all in same
        cluster, else endpoint.id (treated as size-1 cluster)."""
        if self.cluster_provider is None:
            return endpoint.id
        clusters = self.cluster_provider.find_clusters()
        for root, members in clusters.items():
            if all(r in members for r in endpoint.roots):
                return f"cluster_{min(members)}"
        return endpoint.id

    # --------------------------------------------------------
    # Observe (6-tuples with cluster_id)
    # --------------------------------------------------------
    def observe_endpoint(self, step, endpoint, position, channel, sensed):
        if sensed < self.signal_threshold:
            return None
        species_name = endpoint.species.name
        cluster_id = self._observer_cluster_id(endpoint)
        self._species_observations.setdefault(species_name, []).append(
            (step, endpoint.id, position, channel, sensed, cluster_id))
        self._species_observations[species_name] = [
            o for o in self._species_observations[species_name]
            if step - o[0] <= self.window
        ]
        return self._check_species(step, species_name, channel)

    # --------------------------------------------------------
    # Weighted cluster check
    # --------------------------------------------------------
    def _check_species(self, step, species_name, channel):
        threshold = self._threshold_for(species_name, step=step)
        recent = [o for o in self._species_observations.get(species_name, [])
                  if o[3] == channel]
        if not recent:
            return None

        # Group observations by cluster_id
        cluster_info = {}
        for obs in recent:
            # Handle both 5-tuple (parent format) and 6-tuple (ours)
            if len(obs) == 6:
                step_, eid, pos, ch, sensed, cluster_id = obs
            else:
                step_, eid, pos, ch, sensed = obs
                cluster_id = eid
            w = self.partner_weights.get(cluster_id, 1.0)
            if cluster_id not in cluster_info:
                cluster_info[cluster_id] = {
                    "weight": w,
                    "endpoints": [eid],
                    "positions": [pos],
                }
            else:
                cluster_info[cluster_id]["endpoints"].append(eid)
                cluster_info[cluster_id]["positions"].append(pos)
                cluster_info[cluster_id]["weight"] = max(
                    cluster_info[cluster_id]["weight"], w)

        distinct_clusters = list(cluster_info.keys())

        if len(distinct_clusters) < self.min_distinct_clusters:
            return None

        total_weight = sum(c["weight"] for c in cluster_info.values())
        if total_weight < threshold:
            return None

        # Cooldown
        key = (species_name, channel)
        if key in self._last_fired_by_species:
            if step - self._last_fired_by_species[key] < self.window:
                return None

        # Optional spatial constraint at cluster level
        if self.region_radius is not None:
            spatial_ok = False
            for anchor_cid in distinct_clusters:
                anchor_pos = cluster_info[anchor_cid]["positions"][0]
                nearby_cids = set()
                for cid, info in cluster_info.items():
                    for p in info["positions"]:
                        if np.hypot(p[0] - anchor_pos[0],
                                    p[1] - anchor_pos[1]) <= self.region_radius:
                            nearby_cids.add(cid)
                            break
                if len(nearby_cids) >= self.min_distinct_clusters:
                    spatial_ok = True
                    break
            if not spatial_ok:
                return None

        event = {
            "step": step,
            "channel": channel,
            "species": species_name,
            "clusters": distinct_clusters,
            "n_clusters": len(distinct_clusters),
            "endpoints": sorted({eid for info in cluster_info.values()
                                 for eid in info["endpoints"]}),
            "n_endpoints": sum(len(info["endpoints"])
                               for info in cluster_info.values()),
            "cluster_weights": {cid: info["weight"]
                                for cid, info in cluster_info.items()},
            "total_weight": total_weight,
        }
        self.quorum_events.append(event)
        self._last_fired_by_species[key] = step
        return event


# ============================================================
# Runner
# ============================================================

def run_cluster_quorum_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None,
    ledger=None, rate_penalty=1.0, reliability_bonus=1.0,
    cluster_provider=None,
    min_distinct_clusters=2,
    cascade_enabled=True,
    cascade_threshold_factor=0.7,
    cascade_duration=25,
    signal_threshold=0.01,
    amplification_boost=0.3,
):
    if quorum_sensor is None:
        quorum_sensor = ClusterAwareQuorumSensor(
            cluster_provider=cluster_provider,
            min_distinct_clusters=min_distinct_clusters,
            amplification_boost=amplification_boost,
            signal_threshold=signal_threshold,
            cascade_enabled=cascade_enabled,
            cascade_threshold_factor=cascade_threshold_factor,
            cascade_duration=cascade_duration,
        )
    if metrics is None:
        metrics = ProtocolMetrics()

    if ledger is not None:
        cluster_ids_seen = set()
        for ep in endpoints:
            cid = quorum_sensor._observer_cluster_id(ep)
            if cid in cluster_ids_seen:
                continue
            cluster_ids_seen.add(cid)
            w = compute_partner_weight(
                ledger, cid, rate_penalty=rate_penalty,
                bonus=reliability_bonus)
            quorum_sensor.set_partner_weight(cid, w)

    endpoint_lookup = {ep.id: ep for ep in endpoints}
    positions = _compute_endpoint_positions(substrate, endpoints)
    defense_history = {ep.id: [] for ep in endpoints}

    for step in range(1, n_steps + 1):
        for ep in endpoints:
            ep.step(dt=1.0)
        field.step(dt=1.0)

        if step == trigger_step:
            before = len(trigger_endpoint.emitted_history)
            ok = trigger_endpoint.emit(field, trigger_channel, trigger_amount)
            if ok and len(trigger_endpoint.emitted_history) > before:
                ch, amt, cost = trigger_endpoint.emitted_history[-1]
                metrics.record_emission(
                    step, trigger_endpoint.id, ch, amt, cost,
                    trigger_endpoint.roots)

        if quorum_sensor.cascade_enabled:
            for ep in endpoints:
                cascade_seen = max(
                    field.get(r, quorum_sensor.cascade_channel)
                    for r in ep.roots)
                if cascade_seen > 0:
                    quorum_sensor.mark_cascade_observed(step, ep)

        for ep in endpoints:
            sensed = ep.receive(field, trigger_channel)
            if sensed > 0:
                metrics.record_sense(step, ep.id, trigger_channel, sensed)
                event = quorum_sensor.observe_endpoint(
                    step, ep, positions.get(ep.id, (0.0, 0.0)),
                    trigger_channel, sensed)
                if event:
                    quorum_sensor.apply_boost_species(event, endpoint_lookup)
                    if quorum_sensor.cascade_enabled:
                        # One cascade emission per cluster (cluster_id sender)
                        cluster_to_rep = {}
                        for eid in event["endpoints"]:
                            ep_emit = endpoint_lookup.get(eid)
                            if ep_emit:
                                cid = quorum_sensor._observer_cluster_id(ep_emit)
                                if cid not in cluster_to_rep:
                                    cluster_to_rep[cid] = ep_emit
                        for cid, rep_ep in cluster_to_rep.items():
                            for r in rep_ep.roots:
                                if hasattr(field, "add_from"):
                                    field.add_from(
                                        cid, r,
                                        quorum_sensor.cascade_channel,
                                        quorum_sensor.cascade_amount)
                                else:
                                    field.add(
                                        r, quorum_sensor.cascade_channel,
                                        quorum_sensor.cascade_amount)

        for ep in endpoints:
            defense_history[ep.id].append(ep.defense_readiness)

    return {
        "metrics": metrics.summary(),
        "quorum_events": quorum_sensor.quorum_events,
        "cascade_events": quorum_sensor.cascade_events,
        "defense_history": defense_history,
        "endpoint_lookup": endpoint_lookup,
        "quorum_sensor": quorum_sensor,
        "metrics_object": metrics,
    }


# ============================================================
# Test helpers
# ============================================================

def _make_substrate(n, strong_edges, weak_w=1.0, strong_w=5.0):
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
        diffusion_rate=0.5, loss=0.0, max_per_step=0.5,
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


def _setup_cluster_quorum_scenario(n, strong_edges, species_name="tomato"):
    forager, my, tr, _ = _make_substrate(
        n=n, strong_edges=strong_edges)
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    species = _make_species(species_name)
    endpoints = []
    for i in range(n):
        ep = TrustAwareEndpoint(
            f"E{i}", [i], species, trust_model=TrustModel())
        ep.attach(forager)
        endpoints.append(ep)
    return forager, sfield, equip, endpoints


# ============================================================
# Validation Tests
# ============================================================

def test_isolated_fires_at_threshold():
    """3 isolated tomatoes, threshold 2, min_distinct 2 → fires."""
    forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
        n=3, strong_edges=[])
    result = run_cluster_quorum_scenario(
        forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15,
        cluster_provider=equip,
        min_distinct_clusters=2,
        cascade_enabled=False)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert tomato_events, "isolated tomatoes should fire"
    ev = tomato_events[0]
    assert ev["n_clusters"] >= 2, f"expected >= 2 clusters: {ev}"
    print(f"  PASS isolated fires       n_clusters={ev['n_clusters']}, "
          f"n_endpoints={ev['n_endpoints']}")


def test_cluster_of_3_does_not_fire():
    """1 cluster of 3 tomatoes → 1 distinct cluster < 2 → doesn't fire."""
    forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
        n=3, strong_edges=[(0, 1), (1, 2)])   # all one cluster
    result = run_cluster_quorum_scenario(
        forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15,
        cluster_provider=equip,
        min_distinct_clusters=2,
        cascade_enabled=False)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert len(tomato_events) == 0, \
        f"cluster of 3 shouldn't fire (only 1 distinct): {tomato_events}"
    print(f"  PASS cluster of 3 no fire  events=0 (1 cluster < 2 min)")


def test_two_clusters_of_2_fires():
    """2 clusters of 2 tomatoes each, threshold 2, min 2 → fires."""
    forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
        n=4, strong_edges=[(0, 1), (2, 3)])
    result = run_cluster_quorum_scenario(
        forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15,
        cluster_provider=equip,
        min_distinct_clusters=2,
        cascade_enabled=False)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert tomato_events, "2 clusters of 2 should fire"
    ev = tomato_events[0]
    assert ev["n_clusters"] >= 2
    print(f"  PASS 2 clusters fire      n_clusters={ev['n_clusters']}, "
          f"n_endpoints={ev['n_endpoints']}")


def test_min_distinct_1_allows_single_cluster():
    """With min_distinct=1, 1 cluster of 2 high-weight members fires."""
    forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
        n=2, strong_edges=[(0, 1)])
    sensor = ClusterAwareQuorumSensor(
        cluster_provider=equip,
        min_distinct_clusters=1,
        amplification_boost=0.3,
        signal_threshold=0.01,
        cascade_enabled=False)
    sensor.set_partner_weight("cluster_0", 2.0)   # high-trust cluster
    result = run_cluster_quorum_scenario(
        forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15,
        quorum_sensor=sensor)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert tomato_events, "single trusted cluster should fire with min=1"
    ev = tomato_events[0]
    assert ev["n_clusters"] == 1
    print(f"  PASS min=1 single cluster  n_clusters={ev['n_clusters']}, "
          f"weight={ev['total_weight']:.2f}")


def test_weighted_cluster_fires_faster():
    """Cluster with weight 2.0 vs 1.0: fires earlier."""
    def run(weight):
        forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
            n=4, strong_edges=[(0, 1), (2, 3)])
        sensor = ClusterAwareQuorumSensor(
            cluster_provider=equip,
            min_distinct_clusters=1,
            amplification_boost=0.3,
            signal_threshold=0.01,
            cascade_enabled=False)
        sensor.set_partner_weight("cluster_0", weight)
        sensor.set_partner_weight("cluster_2", 1.0)
        result = run_cluster_quorum_scenario(
            forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=20,
            quorum_sensor=sensor)
        tomato_events = [e for e in result["quorum_events"]
                         if e["species"] == "tomato"]
        return tomato_events[0]["step"] if tomato_events else 999

    t_high = run(2.0)
    t_low = run(1.0)
    assert t_high < t_low, f"high {t_high} not < low {t_low}"
    print(f"  PASS weighted cluster    high-weight @{t_high} < low @{t_low}")


def test_no_cluster_provider_fallback():
    """No cluster_provider → all endpoints treated as own clusters (Brick 21-like)."""
    forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
        n=3, strong_edges=[(0, 1), (1, 2)])   # would be one cluster if enabled
    result = run_cluster_quorum_scenario(
        forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15,
        cluster_provider=None,   # no provider
        min_distinct_clusters=2,
        cascade_enabled=False)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert tomato_events, "without provider, endpoints are own clusters"
    ev = tomato_events[0]
    assert ev["n_clusters"] >= 2, f"expected >=2 distinct: {ev}"
    print(f"  PASS no provider fallback  n_clusters={ev['n_clusters']}")


def test_cluster_dissolution_reverts():
    """Cluster breaks mid-run → endpoints revert to own clusters."""
    forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
        n=3, strong_edges=[(0, 1), (1, 2)])
    # Break edges before signal arrives
    for p, c in forager.transport._edges():
        forager.transport.conductance[frozenset((p, c))] = 1.0
    result = run_cluster_quorum_scenario(
        forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15,
        cluster_provider=equip,
        min_distinct_clusters=2,
        cascade_enabled=False)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert tomato_events, "should fire as isolated clusters after dissolution"
    ev = tomato_events[0]
    assert ev["n_clusters"] >= 2
    print(f"  PASS dissolution reverts   n_clusters={ev['n_clusters']}")


def test_interface_consistent():
    """Expected methods present."""
    sensor = ClusterAwareQuorumSensor(cluster_provider=None)
    for m in ("_observer_cluster_id", "observe_endpoint",
              "_check_species"):
        assert hasattr(sensor, m) and callable(getattr(sensor, m))
    for attr in ("cluster_provider", "min_distinct_clusters"):
        assert hasattr(sensor, attr)
    print("  PASS interface consistent")


def test_determinism():
    """Same setup → same quorum event."""
    def run():
        forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
            n=4, strong_edges=[(0, 1), (2, 3)])
        result = run_cluster_quorum_scenario(
            forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=15,
            cluster_provider=equip, min_distinct_clusters=2,
            cascade_enabled=False)
        return tuple((e["species"], e["step"], e["n_clusters"])
                     for e in result["quorum_events"])
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          events={r1}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 26 — Cluster Quorum Validation")
    print("=" * 72)
    test_isolated_fires_at_threshold()
    test_cluster_of_3_does_not_fire()
    test_two_clusters_of_2_fires()
    test_min_distinct_1_allows_single_cluster()
    test_weighted_cluster_fires_faster()
    test_no_cluster_provider_fallback()
    test_cluster_dissolution_reverts()
    test_interface_consistent()
    test_determinism()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def _mean_defense(result, eps):
    n = len(result["defense_history"][eps[0].id])
    return [float(np.mean([result["defense_history"][ep.id][t]
                            for ep in eps]))
            for t in range(n)]


def demo():
    """Two panels:
    Left:  isolated tomatoes (3 clusters) → fires
    Right: clustered tomatoes (1 cluster) → doesn't fire
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    for ax, (label, strong, color) in zip(axes, [
        ("3 isolated tomatoes (3 clusters)", [], "seagreen"),
        ("3 clustered tomatoes (1 cluster)", [(0, 1), (1, 2)], "firebrick"),
    ]):
        forager, sfield, equip, endpoints = _setup_cluster_quorum_scenario(
            n=3, strong_edges=strong)
        result = run_cluster_quorum_scenario(
            forager, sfield, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=15,
            cluster_provider=equip,
            min_distinct_clusters=2,
            cascade_enabled=False)

        xs = list(range(len(result["defense_history"][endpoints[0].id])))
        ax.plot(xs, _mean_defense(result, endpoints),
                lw=2, color=color, label="mean defense")
        for ev in result["quorum_events"]:
            ax.axvline(ev["step"], color=color, ls="--", alpha=0.5)

        events_summary = ", ".join(
            f"{e['species']}@{e['step']}(clusters={e['n_clusters']})"
            for e in result["quorum_events"])
        ax.set_xlabel("step")
        ax.set_ylabel("mean defense readiness")
        ax.set_title(f"{label}\nevents: {events_summary or 'none'}")
        ax.legend(fontsize=9); ax.grid(alpha=0.3)
        ax.set_ylim(-0.02, 0.55)

    plt.suptitle("Brick 26 — Cluster Quorum: clustering erodes quorum contribution",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
