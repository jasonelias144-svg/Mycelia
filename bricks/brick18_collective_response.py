"""
brick18_collective_response.py
==============================
Brick 18 — closes the protocol cycle (Bricks 14-18).

Two pieces:

1. QuorumSensor — detects when >= quorum_threshold DISTINCT endpoints
   sense the same channel above threshold within `window` steps.
   On firing: collective defense boost + event logged.

2. ProtocolMetrics — delivery ratio, mean latency, energy per delivery.

Plus `run_collective_defense_scenario(...)` — scenario runner.

Emergent target: a weak signal (below individual threshold) that is
sensed by enough endpoints triggers a quorum -> collective defense.
Individual sensing fails; collective succeeds.

Dependency: brick14..brick17.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import PlantEndpoint, SignalRegisters, Species
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint, UNKNOWN_SENDER,
)
from brick17_resource_exchange import TradeLedger, TradingEndpoint


# ============================================================
# Brick 18a: QuorumSensor
# ============================================================

class QuorumSensor:
    """Detects collective response events.

    A quorum event fires when >= quorum_threshold distinct endpoints
    sense the same channel above signal_threshold within `window`
    steps (optionally spatially constrained by region_radius).
    """

    def __init__(self, quorum_threshold=3, signal_threshold=0.15,
                 window=20, region_radius=None, amplification_boost=0.3):
        self.quorum_threshold = int(quorum_threshold)
        self.signal_threshold = float(signal_threshold)
        self.window = int(window)
        self.region_radius = region_radius
        self.amplification_boost = float(amplification_boost)
        self.quorum_events = []
        self._observations = []
        self._last_fired = {}

    def observe(self, step, endpoint_id, position, channel, sensed):
        if sensed < self.signal_threshold:
            return None
        self._observations.append(
            (step, endpoint_id, position, channel, sensed))
        self._observations = [o for o in self._observations
                              if step - o[0] <= self.window]
        return self._check(step, channel)

    def _check(self, step, channel):
        recent = [o for o in self._observations if o[3] == channel]
        if len(recent) < self.quorum_threshold:
            return None

        if self.region_radius is not None:
            spatial_ok = False
            for anchor in recent:
                ax, ay = anchor[2]
                nearby_ids = set()
                for o in recent:
                    if np.hypot(o[2][0] - ax, o[2][1] - ay) <= self.region_radius:
                        nearby_ids.add(o[1])
                if len(nearby_ids) >= self.quorum_threshold:
                    spatial_ok = True
                    break
            if not spatial_ok:
                return None

        if channel in self._last_fired:
            if step - self._last_fired[channel] < self.window:
                return None

        distinct = sorted({o[1] for o in recent})
        if len(distinct) < self.quorum_threshold:
            return None

        event = {
            "step": step,
            "channel": channel,
            "endpoints": distinct,
            "n_endpoints": len(distinct),
        }
        self.quorum_events.append(event)
        self._last_fired[channel] = step
        return event

    def apply_boost(self, event, endpoint_lookup):
        for eid in event["endpoints"]:
            ep = endpoint_lookup.get(eid)
            if ep is not None:
                ep.defense_readiness = min(
                    1.0, ep.defense_readiness + self.amplification_boost)

    def reset(self):
        self.quorum_events = []
        self._observations = []
        self._last_fired = {}


# ============================================================
# Brick 18b: ProtocolMetrics
# ============================================================

class ProtocolMetrics:
    """Protocol-level metrics tracker."""

    def __init__(self, delivery_window=30):
        self.delivery_window = int(delivery_window)
        self.emissions = []
        self.senses = []
        self.delivered = set()
        self.latencies = []

    def record_emission(self, step, sender, channel, amount, cost, roots):
        idx = len(self.emissions)
        self.emissions.append({
            "step": step, "sender": sender, "channel": channel,
            "amount": amount, "cost": cost, "roots": list(roots),
            "delivered": False, "latency": None,
        })
        return idx

    def record_sense(self, step, receiver, channel, sensed):
        if sensed <= 0:
            return None
        self.senses.append((step, receiver, channel, sensed))
        for i, em in enumerate(self.emissions):
            if em["delivered"]:
                continue
            if em["channel"] != channel:
                continue
            if em["sender"] == receiver:
                continue
            if em["step"] > step:
                continue
            if step - em["step"] > self.delivery_window:
                continue
            em["delivered"] = True
            em["latency"] = step - em["step"]
            self.delivered.add(i)
            self.latencies.append(step - em["step"])
            return i
        return None

    def summary(self):
        n_em = len(self.emissions)
        n_del = len(self.delivered)
        total_cost = sum(e["cost"] for e in self.emissions)
        delivered_cost = sum(
            e["cost"] for i, e in enumerate(self.emissions)
            if i in self.delivered)
        return {
            "n_emissions": n_em,
            "n_delivered": n_del,
            "delivery_ratio": (n_del / n_em) if n_em else 0.0,
            "mean_latency": (float(np.mean(self.latencies))
                             if self.latencies else 0.0),
            "total_energy": total_cost,
            "energy_per_delivery": ((delivered_cost / n_del)
                                     if n_del else 0.0),
        }


# ============================================================
# Scenario runner
# ============================================================

def _compute_endpoint_positions(substrate, endpoints):
    if hasattr(substrate, "mycelium"):
        agents = substrate.mycelium.agents
    elif hasattr(substrate, "agents"):
        agents = substrate.agents
    else:
        return {ep.id: (0.0, 0.0) for ep in endpoints}
    agent_map = {a.agent_id: a for a in agents}
    positions = {}
    for ep in endpoints:
        if ep.roots and ep.roots[0] in agent_map:
            a = agent_map[ep.roots[0]]
            positions[ep.id] = (a.x, a.y)
        else:
            positions[ep.id] = (0.0, 0.0)
    return positions


def run_collective_defense_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None,
):
    if quorum_sensor is None:
        quorum_sensor = QuorumSensor()
    if metrics is None:
        metrics = ProtocolMetrics()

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

        for ep in endpoints:
            sensed = ep.receive(field, trigger_channel)
            if sensed > 0:
                metrics.record_sense(step, ep.id, trigger_channel, sensed)
                event = quorum_sensor.observe(
                    step, ep.id, positions.get(ep.id, (0.0, 0.0)),
                    trigger_channel, sensed)
                if event:
                    quorum_sensor.apply_boost(event, endpoint_lookup)

        for ep in endpoints:
            defense_history[ep.id].append(ep.defense_readiness)

    return {
        "metrics": metrics.summary(),
        "quorum_events": quorum_sensor.quorum_events,
        "defense_history": defense_history,
        "endpoint_lookup": endpoint_lookup,
        "quorum_sensor": quorum_sensor,
        "metrics_object": metrics,
    }


# ============================================================
# Test helpers
# ============================================================

def _mini_substrate(n_agents):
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


def _test_species():
    """Test species: high individual threshold (0.5), no defense decay,
    sensitivity 1.0."""
    return Species(
        name="test_tomato",
        defense_sensitivity={"herbivory": 1.0},
        emission_cost={"herbivory": 0.1},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.5,
        defense_decay=0.0,
    )


def _build_4_endpoints(n=4, trust_model=None):
    sub = _mini_substrate(n)
    field = ProvenanceSignalField(sub, diffusion_rate=0.4,
                                  default_decay=0.0)
    species = _test_species()
    endpoints = [
        TrustAwareEndpoint(f"E{i}", [i], species, trust_model=trust_model)
        for i in range(n)
    ]
    for ep in endpoints:
        ep.attach(sub)
    return sub, field, endpoints


# ============================================================
# Validation Tests
# ============================================================

def test_quorum_fires_on_threshold():
    """3+ endpoints sensing above threshold -> quorum fires."""
    sub, field, endpoints = _build_4_endpoints(4)
    sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.05,
                          amplification_boost=0.3)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.8,
        trigger_step=1, n_steps=20, quorum_sensor=sensor)
    assert len(result["quorum_events"]) >= 1, "quorum did not fire"
    ev = result["quorum_events"][0]
    assert ev["n_endpoints"] >= 3, f"too few endpoints: {ev}"
    print(f"  PASS quorum fires         n_endpoints={ev['n_endpoints']}, "
          f"step={ev['step']}")


def test_quorum_below_threshold_no_fire():
    """Only 2 endpoints observing -> no quorum."""
    sub, field, endpoints = _build_4_endpoints(2)  # only 2 endpoints
    sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.05)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.8,
        trigger_step=1, n_steps=20, quorum_sensor=sensor)
    assert len(result["quorum_events"]) == 0, \
        f"quorum fired with only 2 endpoints: {result['quorum_events']}"
    print(f"  PASS below threshold      events=0 (only 2 endpoints)")


def test_quorum_boost_applied():
    """Quorum firing boosts defense_readiness of participants."""
    sub, field, endpoints = _build_4_endpoints(4)
    sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.05,
                          amplification_boost=0.3)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.8,
        trigger_step=1, n_steps=10, quorum_sensor=sensor)
    assert len(result["quorum_events"]) >= 1
    peak = {ep.id: max(result["defense_history"][ep.id])
            for ep in endpoints[1:]}  # E1, E2, E3
    for eid, p in peak.items():
        assert p > 0.2, f"{eid} not boosted: {p}"
    print(f"  PASS quorum boost         peaks={ {k: round(v,2) for k,v in peak.items()} }")


def test_quorum_cooldown():
    """Quorum does not refire within window."""
    sub, field, endpoints = _build_4_endpoints(4)
    sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.05,
                          window=20)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.8,
        trigger_step=1, n_steps=30, quorum_sensor=sensor)
    # Should fire once in 30 steps (window=20 means fires can't overlap)
    n_events = len(result["quorum_events"])
    assert n_events == 1, f"expected 1 firing, got {n_events}"
    print(f"  PASS quorum cooldown      events={n_events} in 30 steps")


def test_quorum_spatial():
    """Spatial constraint: endpoints must be within region_radius."""
    # 3 far apart: no spatial quorum
    sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.1,
                          region_radius=10.0)
    sensor.observe(1, "A", (0, 0), "herbivory", 0.5)
    sensor.observe(1, "B", (50, 50), "herbivory", 0.5)
    sensor.observe(1, "C", (100, 100), "herbivory", 0.5)
    assert len(sensor.quorum_events) == 0, "spatial constraint violated"

    # 3 close together: quorum fires
    sensor2 = QuorumSensor(quorum_threshold=3, signal_threshold=0.1,
                           region_radius=15.0)
    sensor2.observe(1, "A", (0, 0), "herbivory", 0.5)
    sensor2.observe(1, "B", (5, 5), "herbivory", 0.5)
    sensor2.observe(1, "C", (10, 0), "herbivory", 0.5)
    assert len(sensor2.quorum_events) == 1, "spatial quorum should fire"
    print(f"  PASS spatial constraint   far=0  close=1")


def test_metrics_delivery_ratio():
    """1 emission, receiver senses -> delivery_ratio = 1.0."""
    sub, field, endpoints = _build_4_endpoints(2)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15)
    m = result["metrics"]
    assert m["n_emissions"] == 1
    assert m["n_delivered"] == 1, f"not delivered: {m}"
    assert abs(m["delivery_ratio"] - 1.0) < 1e-9
    print(f"  PASS delivery ratio       {m['delivery_ratio']:.2f} "
          f"({m['n_delivered']}/{m['n_emissions']})")


def test_metrics_no_delivery():
    """Emission with no propagation -> delivery_ratio = 0.0."""
    sub = _mini_substrate(2)
    field = ProvenanceSignalField(sub, diffusion_rate=0.0,  # no spread
                                  default_decay=0.0)
    species = _test_species()
    endpoints = [TrustAwareEndpoint(f"E{i}", [i], species)
                 for i in range(2)]
    for ep in endpoints:
        ep.attach(sub)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=10)
    m = result["metrics"]
    assert m["n_delivered"] == 0, f"delivered despite no propagation: {m}"
    assert m["delivery_ratio"] == 0.0
    print(f"  PASS no delivery          ratio=0.0")


def test_metrics_latency():
    """Receiver senses at step > emission step -> latency > 0."""
    sub, field, endpoints = _build_4_endpoints(2)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15)
    m = result["metrics"]
    assert m["mean_latency"] >= 1, f"latency too short: {m['mean_latency']}"
    print(f"  PASS latency              mean={m['mean_latency']:.1f} steps")


def test_metrics_energy_per_delivery():
    """energy_per_delivery = delivered cost / n_delivered."""
    sub, field, endpoints = _build_4_endpoints(2)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15)
    m = result["metrics"]
    # Test species emission_cost = 0.1, amount = 0.5, cost = 0.05
    # 1 emission, 1 delivery -> energy_per_delivery = 0.05
    assert abs(m["energy_per_delivery"] - 0.05) < 1e-9, f"got {m}"
    print(f"  PASS energy per delivery  {m['energy_per_delivery']:.3f}")


def test_emergent_collective_defense():
    """Key test: individual sensing fails, quorum succeeds.

    Signal at E1-E3 peaks below their individual threshold (0.5),
    so they never individually defend.  Quorum fires and boosts
    all of them anyway.
    """
    sub, field, endpoints = _build_4_endpoints(4)
    sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.05,
                          amplification_boost=0.3)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.8,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)

    E1, E2, E3 = endpoints[1], endpoints[2], endpoints[3]
    assert len(E1.received_history) == 0, \
        f"E1 individually defended: {E1.received_history}"
    assert len(E2.received_history) == 0, \
        f"E2 individually defended: {E2.received_history}"
    assert len(E3.received_history) == 0, \
        f"E3 individually defended: {E3.received_history}"

    peak_E1 = max(result["defense_history"][E1.id])
    peak_E2 = max(result["defense_history"][E2.id])
    peak_E3 = max(result["defense_history"][E3.id])
    assert peak_E1 > 0.2, f"E1 not quorum-boosted: {peak_E1}"
    assert peak_E2 > 0.2, f"E2 not quorum-boosted: {peak_E2}"
    assert peak_E3 > 0.2, f"E3 not quorum-boosted: {peak_E3}"
    print(f"  PASS emergent collective  individual=0, "
          f"quorum peaks: E1={peak_E1:.2f} E2={peak_E2:.2f} E3={peak_E3:.2f}")


def test_individual_alone_fails():
    """Same setup, quorum threshold impossible -> no defense."""
    sub, field, endpoints = _build_4_endpoints(4)
    sensor = QuorumSensor(quorum_threshold=99, signal_threshold=0.05)
    result = run_collective_defense_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.8,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)

    for ep in endpoints[1:]:
        peak = max(result["defense_history"][ep.id])
        assert peak == 0.0, f"{ep.id} defended without quorum: {peak}"
    print(f"  PASS individual alone fails  defense=0 for E1-E3")


def test_interface_consistent():
    """Expected methods present on all Brick 18 classes."""
    sensor = QuorumSensor()
    for m in ("observe", "apply_boost", "reset"):
        assert hasattr(sensor, m) and callable(getattr(sensor, m))
    metrics = ProtocolMetrics()
    for m in ("record_emission", "record_sense", "summary"):
        assert hasattr(metrics, m) and callable(getattr(metrics, m))
    assert hasattr(run_collective_defense_scenario, "__call__")
    print("  PASS interface consistent")


def test_determinism():
    """Same setup + sequence -> same result."""
    def run():
        sub, field, endpoints = _build_4_endpoints(4)
        sensor = QuorumSensor(quorum_threshold=3, signal_threshold=0.05,
                              amplification_boost=0.3)
        result = run_collective_defense_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.8,
            trigger_step=1, n_steps=15, quorum_sensor=sensor)
        return (len(result["quorum_events"]),
                result["quorum_events"][0]["step"] if result["quorum_events"] else -1,
                result["metrics"]["delivery_ratio"])
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 18 — Collective Response Validation")
    print("=" * 72)
    test_quorum_fires_on_threshold()
    test_quorum_below_threshold_no_fire()
    test_quorum_boost_applied()
    test_quorum_cooldown()
    test_quorum_spatial()
    test_metrics_delivery_ratio()
    test_metrics_no_delivery()
    test_metrics_latency()
    test_metrics_energy_per_delivery()
    test_emergent_collective_defense()
    test_individual_alone_fails()
    test_interface_consistent()
    test_determinism()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two scenarios side-by-side.  Same substrate, same trigger.
    Left: no quorum (control).  Right: quorum enabled.
    """
    def run(enable_quorum):
        sub, field, endpoints = _build_4_endpoints(4)
        sensor = QuorumSensor(
            quorum_threshold=3 if enable_quorum else 99,
            signal_threshold=0.05, amplification_boost=0.3)
        result = run_collective_defense_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.8,
            trigger_step=1, n_steps=20, quorum_sensor=sensor)
        return endpoints, result

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    for ax, enable_quorum in zip(axes, [False, True]):
        endpoints, result = run(enable_quorum)

        # Defense readiness over time per endpoint
        xs = list(range(len(result["defense_history"]["E0"])))
        for ep in endpoints:
            hist = result["defense_history"][ep.id]
            ax.plot(xs, hist, lw=2, label=ep.id,
                    color=("darkorange" if ep.id == "E0"
                           else "steelblue" if ep.id == "E1"
                           else "seagreen" if ep.id == "E2"
                           else "firebrick"))

        # Quorum fire marker
        if result["quorum_events"]:
            step = result["quorum_events"][0]["step"]
            ax.axvline(step, color="red", ls="--", alpha=0.6,
                       label=f"quorum @ step {step}")

        # Individual threshold reference
        ax.axhline(0.5, color="gray", ls=":", alpha=0.5,
                   label="species threshold (0.5)")

        title = ("With quorum" if enable_quorum
                 else "Without quorum (control)")
        m = result["metrics"]
        ax.set_title(f"{title}\n"
                     f"delivery={m['delivery_ratio']:.2f}, "
                     f"latency={m['mean_latency']:.1f}, "
                     f"energy/deliv={m['energy_per_delivery']:.3f}")
        ax.set_xlabel("step")
        ax.set_ylabel("defense readiness")
        ax.legend(fontsize=8, loc="upper right")
        ax.grid(alpha=0.3)
        ax.set_ylim(-0.02, 0.55)

    plt.suptitle("Brick 18 — Collective Defense Response", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
