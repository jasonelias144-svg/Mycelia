"""
brick21_quorum_amplification.py
===============================
Brick 21 of the artificial mycelial network architecture.

Two coupled mechanisms closing the protocol extension cycle:

  1. Weighted quorum counting (rate_history -> partner weight)
     - compute_partner_weight(ledger, endpoint_id) reads mean rate
       from PricingLedger.rate_history, converts to weight in
       [1.0, 1.0 + bonus].
     - Quorum threshold applied to WEIGHTED SUM of distinct endpoints.
     - Trusted partners fire with fewer observations.

  2. Cascade (species-fire -> threshold reduction for other species)
     - When a species fires, cascade signal emitted from participants
       at `cascade_channel`.
     - Cascade propagates via Brick 15 (fields).
     - Observing cascade marks `cascade_reduced_until[species]`.
     - Other species' thresholds reduced by `cascade_threshold_factor`
       for `cascade_duration` steps.

Emergent: trusted partners fire faster; one species firing accelerates
other species via cascade.

Dependency: brick14..brick20.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint,
)
from brick17_resource_exchange import TradeLedger
from brick18_collective_response import (
    ProtocolMetrics, _compute_endpoint_positions, _mini_substrate,
)
from brick19_multispecies_quorum import (
    SpeciesQuorumSensor, DEFAULT_QUORUM_THRESHOLDS,
    _make_species, _setup_multispecies,
)
from brick20_trust_gated_trade import PricingLedger


# ============================================================
# Brick 21a: Partner weight from rate_history
# ============================================================

def compute_partner_weight(ledger, endpoint_id, rate_penalty=1.0, bonus=1.0):
    """Compute a weight in [1.0, 1.0 + bonus] from rate_history.

    A proposer whose historical mean rate is near 1.0 (high trust)
    gets weight ~ 1.0 + bonus.  A proposer whose mean rate is near
    1.0 + rate_penalty (low trust) gets weight ~1.0.  No history -> 1.0.

    Args:
        ledger: PricingLedger or TradeLedger with `rate_history` dict
        endpoint_id: proposer's ID (whatever key is in rate_history)
        rate_penalty: penalty applied in rate formula (typically from ledger)
        bonus: max additional weight (default 1.0 -> weights in [1.0, 2.0])
    """
    rate_history = getattr(ledger, "rate_history", {})
    rates = rate_history.get(endpoint_id, [])
    if not rates:
        return 1.0
    mean_rate = float(np.mean(rates))
    if rate_penalty <= 0:
        return 1.0 + bonus
    reliability = max(0.0, min(1.0, 1.0 - (mean_rate - 1.0) / rate_penalty))
    return 1.0 + bonus * reliability


# ============================================================
# Brick 21b: AmplificationQuorumSensor
# ============================================================

class AmplificationQuorumSensor(SpeciesQuorumSensor):
    """Species-quorum sensor with weighted counting and cascade."""

    def __init__(self, *,
                 cascade_enabled=True,
                 cascade_channel="cascade",
                 cascade_amount=0.3,
                 cascade_threshold_factor=0.7,
                 cascade_duration=20,
                 min_distinct_endpoints=1,
                 **kwargs):
        super().__init__(**kwargs)
        self.cascade_enabled = bool(cascade_enabled)
        self.cascade_channel = cascade_channel
        self.cascade_amount = float(cascade_amount)
        self.cascade_threshold_factor = float(cascade_threshold_factor)
        self.cascade_duration = int(cascade_duration)
        self.min_distinct_endpoints = int(min_distinct_endpoints)
        self.partner_weights = {}          # endpoint_id -> float
        self._cascade_reduced_until = {}   # species_name -> step
        self.cascade_events = []

    # --------------------------------------------------------
    # Partner weights
    # --------------------------------------------------------
    def set_partner_weight(self, endpoint_id, weight):
        self.partner_weights[endpoint_id] = float(weight)

    def clear_partner_weights(self):
        self.partner_weights = {}

    # --------------------------------------------------------
    # Cascade observation
    # --------------------------------------------------------
    def mark_cascade_observed(self, step, endpoint):
        if not self.cascade_enabled:
            return
        species_name = endpoint.species.name
        new_until = step + self.cascade_duration
        old_until = self._cascade_reduced_until.get(species_name, -1)
        if new_until > old_until:
            self._cascade_reduced_until[species_name] = new_until
            self.cascade_events.append({
                "step": step,
                "species": species_name,
                "reduced_until": new_until,
            })

    # --------------------------------------------------------
    # Threshold lookup (cascade-aware)
    # --------------------------------------------------------
    def _threshold_for(self, species_name, step=None):
        base = self.species_quorum_thresholds.get(
            species_name, self.quorum_threshold)
        if step is not None and self.cascade_enabled:
            until = self._cascade_reduced_until.get(species_name, -1)
            if step <= until:
                return base * self.cascade_threshold_factor
        return base

    # --------------------------------------------------------
    # Weighted quorum check
    # --------------------------------------------------------
    def _check_species(self, step, species_name, channel):
        threshold = self._threshold_for(species_name, step=step)
        recent = [o for o in self._species_observations.get(species_name, [])
                  if o[3] == channel]
        if not recent:
            return None

        per_endpoint = {}
        for o in recent:
            eid = o[1]
            w = self.partner_weights.get(eid, 1.0)
            per_endpoint[eid] = max(per_endpoint.get(eid, 0.0), w)
        distinct = sorted(per_endpoint.keys())

        if len(distinct) < self.min_distinct_endpoints:
            return None
        total_weight = sum(per_endpoint.values())
        if total_weight < threshold:
            return None

        key = (species_name, channel)
        if key in self._last_fired_by_species:
            if step - self._last_fired_by_species[key] < self.window:
                return None

        if self.region_radius is not None:
            spatial_ok = False
            for anchor in recent:
                ax, ay = anchor[2]
                nearby = {}
                for o in recent:
                    if np.hypot(o[2][0] - ax, o[2][1] - ay) <= self.region_radius:
                        eid = o[1]
                        w = self.partner_weights.get(eid, 1.0)
                        nearby[eid] = max(nearby.get(eid, 0.0), w)
                if sum(nearby.values()) >= threshold:
                    spatial_ok = True
                    break
            if not spatial_ok:
                return None

        event = {
            "step": step,
            "channel": channel,
            "species": species_name,
            "endpoints": distinct,
            "n_endpoints": len(distinct),
            "total_weight": total_weight,
        }
        self.quorum_events.append(event)
        self._last_fired_by_species[key] = step
        return event

    def reset(self):
        super().reset()
        self._cascade_reduced_until = {}
        self.cascade_events = []


# ============================================================
# Brick 21c: Runner
# ============================================================

def run_amplified_quorum_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None,
    ledger=None, rate_penalty=1.0, reliability_bonus=1.0,
):
    """Same shape as Brick 19's runner, plus cascade emission + observation."""
    if quorum_sensor is None:
        quorum_sensor = AmplificationQuorumSensor()
    if metrics is None:
        metrics = ProtocolMetrics()

    if ledger is not None:
        for ep in endpoints:
            w = compute_partner_weight(
                ledger, ep.id, rate_penalty=rate_penalty, bonus=reliability_bonus)
            quorum_sensor.set_partner_weight(ep.id, w)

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
                        for eid in event["endpoints"]:
                            ep_emit = endpoint_lookup.get(eid)
                            if ep_emit:
                                for r in ep_emit.roots:
                                    if hasattr(field, "add_from"):
                                        field.add_from(
                                            ep_emit.id, r,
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
# Validation Tests
# ============================================================

def test_partner_weight_from_history():
    """High-trust history -> weight ~2.0; medium -> ~1.5; low -> ~1.08."""
    ledger = PricingLedger(rate_penalty=1.0)
    ledger.rate_history["A"] = [1.05, 1.05, 1.05]
    ledger.rate_history["B"] = [1.5, 1.5]
    ledger.rate_history["C"] = [1.9, 1.95]
    w_A = compute_partner_weight(ledger, "A", rate_penalty=1.0, bonus=1.0)
    w_B = compute_partner_weight(ledger, "B", rate_penalty=1.0, bonus=1.0)
    w_C = compute_partner_weight(ledger, "C", rate_penalty=1.0, bonus=1.0)
    assert abs(w_A - 1.95) < 1e-9, f"A={w_A}"
    assert abs(w_B - 1.5) < 1e-9, f"B={w_B}"
    assert abs(w_C - 1.075) < 1e-9, f"C={w_C}"
    print(f"  PASS partner weight calc  A={w_A:.2f} B={w_B:.2f} C={w_C:.2f}")


def test_partner_weight_no_history():
    """Unknown proposer -> weight 1.0."""
    ledger = PricingLedger()
    w = compute_partner_weight(ledger, "nobody", rate_penalty=1.0, bonus=1.0)
    assert w == 1.0, f"got {w}"
    print(f"  PASS partner weight no history  w={w}")


def test_partner_weight_zero_penalty():
    """rate_penalty=0 disables pricing -> weight = 1+bonus (max)."""
    ledger = PricingLedger()
    ledger.rate_history["A"] = [1.0]
    w = compute_partner_weight(ledger, "A", rate_penalty=0.0, bonus=1.0)
    assert abs(w - 2.0) < 1e-9
    print(f"  PASS zero penalty         w={w}")


def test_trusted_partner_fires_alone():
    """Trusted partner (weight 2.0) fires alone at threshold 2;
    stranger (weight 1.0) doesn't."""
    def run(weight):
        sub, field, endpoints = _setup_multispecies(["tomato", "tomato"])
        sensor = AmplificationQuorumSensor(
            amplification_boost=0.3, signal_threshold=0.01,
            cascade_enabled=False)
        sensor.set_partner_weight("E0", weight)
        sensor.set_partner_weight("E1", 1.0)
        result = run_amplified_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=15, quorum_sensor=sensor)
        return [e for e in result["quorum_events"]
                if e["species"] == "tomato"]

    trusted = run(2.0)
    stranger = run(1.0)
    assert trusted and trusted[0]["n_endpoints"] == 1, \
        f"trusted alone should fire: {trusted}"
    assert trusted[0]["step"] <= 2, \
        f"trusted fired late: {trusted[0]['step']}"
    assert stranger and stranger[0]["n_endpoints"] == 2, \
        f"stranger should need 2: {stranger}"
    print(f"  PASS trusted fires alone  trusted@step{trusted[0]['step']} "
          f"(n=1), stranger@step{stranger[0]['step']} (n=2)")


def test_trusted_partner_fires_earlier_than_stranger():
    """Same scenario: trusted partner fires before stranger."""
    def run(weight):
        sub, field, endpoints = _setup_multispecies(["tomato", "tomato"])
        sensor = AmplificationQuorumSensor(
            amplification_boost=0.3, signal_threshold=0.01,
            cascade_enabled=False)
        sensor.set_partner_weight("E0", weight)
        sensor.set_partner_weight("E1", 1.0)
        result = run_amplified_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=20, quorum_sensor=sensor)
        events = [e for e in result["quorum_events"]
                  if e["species"] == "tomato"]
        return events[0]["step"] if events else 999

    t_trusted = run(2.0)
    t_stranger = run(1.0)
    assert t_trusted < t_stranger, \
        f"trusted {t_trusted} not earlier than stranger {t_stranger}"
    print(f"  PASS timing difference    trusted@{t_trusted} < stranger@{t_stranger}")


def test_cascade_reduces_threshold():
    """3 tomatoes + 4 pines: tomato fires, cascade reduces pine
    threshold, pine fires with 4 pines."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato", "pine", "pine", "pine", "pine"])
    sensor = AmplificationQuorumSensor(
        amplification_boost=0.3, signal_threshold=0.01,
        cascade_enabled=True, cascade_threshold_factor=0.7,
        cascade_duration=25)
    result = run_amplified_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=30, quorum_sensor=sensor)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert tomato_events, "tomato didn't fire"
    assert pine_events, f"pine didn't fire: {result['quorum_events']}"
    print(f"  PASS cascade enables fire  tomato@{tomato_events[0]['step']}, "
          f"pine@{pine_events[0]['step']}")


def test_cascade_disabled_pine_doesnt_fire():
    """Same setup with cascade disabled -> pine doesn't fire."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato", "pine", "pine", "pine", "pine"])
    sensor = AmplificationQuorumSensor(
        amplification_boost=0.3, signal_threshold=0.01,
        cascade_enabled=False)
    result = run_amplified_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=30, quorum_sensor=sensor)
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert len(pine_events) == 0, f"pine fired without cascade: {pine_events}"
    print(f"  PASS cascade disabled      pine events=0")


def test_cascade_emits_signal():
    """Cascade leaves observable signal in field."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato"])
    sensor = AmplificationQuorumSensor(
        amplification_boost=0.3, signal_threshold=0.01,
        cascade_enabled=True, cascade_amount=0.3)
    result = run_amplified_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)
    total_cascade = sum(
        sum(d.values())
        for d in (field.delivered_from(r, "cascade") for r in range(3)))
    assert total_cascade > 0, f"no cascade emitted: {total_cascade}"
    print(f"  PASS cascade signal        total={total_cascade:.3f}")


def test_cascade_requires_species_fire():
    """No species fire -> no cascade."""
    sub, field, endpoints = _setup_multispecies(["tomato", "tomato"])
    sensor = AmplificationQuorumSensor(
        amplification_boost=0.3, signal_threshold=0.01,
        cascade_enabled=True)
    # Only trigger with 1 tomato firing — threshold 2, doesn't fire
    # Actually only 2 tomatoes, threshold 2 -> will fire eventually.
    # Use n_steps=2 to prevent full propagation
    result = run_amplified_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=2, quorum_sensor=sensor)
    total_cascade = sum(
        sum(d.values())
        for d in (field.delivered_from(r, "cascade") for r in range(2)))
    assert total_cascade == 0, f"cascade emitted without species fire: "
    print(f"  PASS no species fire no cascade  total={total_cascade}")


def test_backward_compat_no_weights():
    """All weights 1.0, no cascade -> behaves like Brick 19."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato"])
    sensor = AmplificationQuorumSensor(
        amplification_boost=0.3, signal_threshold=0.01,
        cascade_enabled=False)
    # No partner weights set (defaults to 1.0)
    result = run_amplified_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 0.5,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert tomato_events, "tomato didn't fire"
    assert tomato_events[0]["n_endpoints"] == 2, \
        f"expected n=2 (threshold 2): {tomato_events[0]}"
    print(f"  PASS backward compat      n_endpoints={tomato_events[0]['n_endpoints']}")


def test_determinism():
    """Same setup + sequence -> same result."""
    def run():
        sub, field, endpoints = _setup_multispecies(
            ["tomato", "tomato", "tomato", "pine", "pine", "pine", "pine"])
        sensor = AmplificationQuorumSensor(
            amplification_boost=0.3, signal_threshold=0.01,
            cascade_enabled=True, cascade_threshold_factor=0.7,
            cascade_duration=25)
        result = run_amplified_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=30, quorum_sensor=sensor)
        return (
            len(result["quorum_events"]),
            tuple((e["species"], e["step"])
                  for e in result["quorum_events"]),
        )
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          events={r1}")


def test_interface_consistent():
    """Expected methods present."""
    sensor = AmplificationQuorumSensor()
    for m in ("set_partner_weight", "clear_partner_weights",
              "mark_cascade_observed", "_threshold_for",
              "_check_species", "observe_endpoint", "apply_boost_species"):
        assert hasattr(sensor, m) and callable(getattr(sensor, m))
    for attr in ("partner_weights", "cascade_events",
                 "_cascade_reduced_until", "cascade_enabled"):
        assert hasattr(sensor, attr)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 21 — Quorum Amplification Validation")
    print("=" * 72)
    test_partner_weight_from_history()
    test_partner_weight_no_history()
    test_partner_weight_zero_penalty()
    test_trusted_partner_fires_alone()
    test_trusted_partner_fires_earlier_than_stranger()
    test_cascade_reduces_threshold()
    test_cascade_disabled_pine_doesnt_fire()
    test_cascade_emits_signal()
    test_cascade_requires_species_fire()
    test_backward_compat_no_weights()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def _species_avg(result, endpoints, species_name):
    eps = [ep for ep in endpoints if ep.species.name == species_name]
    if not eps:
        return []
    n = len(result["defense_history"][endpoints[0].id])
    return [float(np.mean([result["defense_history"][ep.id][t]
                            for ep in eps]))
            for t in range(n)]


def demo():
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: weighted vs unweighted (2 tomatoes, threshold 2)
    ax = axes[0]
    for label, weight, color in [("unweighted (all 1.0)", 1.0, "steelblue"),
                                  ("trusted E0 (weight 2.0)", 2.0, "darkorange")]:
        sub, field, endpoints = _setup_multispecies(["tomato", "tomato"])
        sensor = AmplificationQuorumSensor(
            amplification_boost=0.3, signal_threshold=0.01,
            cascade_enabled=False)
        sensor.set_partner_weight("E0", weight)
        result = run_amplified_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=15, quorum_sensor=sensor)
        xs = list(range(len(result["defense_history"]["E0"])))
        ax.plot(xs, _species_avg(result, endpoints, "tomato"),
                lw=2, color=color, label=label)
        for ev in result["quorum_events"]:
            ax.axvline(ev["step"], color=color, ls="--", alpha=0.4)
    ax.set_xlabel("step")
    ax.set_ylabel("mean defense readiness (tomatoes)")
    ax.set_title("Weighted quorum:\ntrusted partner fires earlier")
    ax.legend(fontsize=9); ax.grid(alpha=0.3)

    # Panel 2: cascade enabled vs disabled (3 tomatoes + 4 pines)
    ax2 = axes[1]
    for label, cascade, color in [("cascade OFF (Brick 19)", False, "steelblue"),
                                   ("cascade ON (Brick 21)", True, "darkorange")]:
        sub, field, endpoints = _setup_multispecies(
            ["tomato", "tomato", "tomato",
             "pine", "pine", "pine", "pine"])
        sensor = AmplificationQuorumSensor(
            amplification_boost=0.3, signal_threshold=0.01,
            cascade_enabled=cascade, cascade_threshold_factor=0.7,
            cascade_duration=25)
        result = run_amplified_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 0.5,
            trigger_step=1, n_steps=30, quorum_sensor=sensor)
        xs = list(range(len(result["defense_history"]["E0"])))
        ax2.plot(xs, _species_avg(result, endpoints, "pine"),
                 lw=2, color=color, label=f"pine, {label}")
        for ev in result["quorum_events"]:
            if ev["species"] == "pine":
                ax2.axvline(ev["step"], color=color, ls="--", alpha=0.4)
    ax2.set_xlabel("step")
    ax2.set_ylabel("mean defense readiness (pines)")
    ax2.set_title("Cascade:\ntomato fire -> pine fires via cascade")
    ax2.legend(fontsize=9); ax2.grid(alpha=0.3)

    plt.suptitle("Brick 21 — Quorum Amplification", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
