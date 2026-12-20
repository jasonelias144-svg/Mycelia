"""
brick19_multispecies_quorum.py
==============================
Brick 19 of the artificial mycelial network architecture.

Extends Brick 18's collective response with species-specific
quorum thresholds.

  - Each species has its own threshold: tomato=2 (fast), bean=3,
    fern=4, pine=5 (slowest — the Ents).
  - Each species' quorum counts only observations by its own kind
    (kin recognition).  A tomato doesn't count toward a pine quorum.
  - When species S's quorum fires:
      * cross_species_amplify=False (default): boost S's endpoints only
      * cross_species_amplify=True:  boost ALL endpoints (broadcast)

Emergent target: tomato quorum fires early (threshold 2), pine
quorum fires late (threshold 5).  Same signal, staggered response
by species.  Community-level defense is not synchronized — it
propagates through the species hierarchy.

Dependency: brick14, brick15, brick16, brick17, brick18.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import PlantEndpoint, Species, SPECIES_LIBRARY
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint, UNKNOWN_SENDER,
)
from brick18_collective_response import (
    QuorumSensor, ProtocolMetrics,
    run_collective_defense_scenario, _compute_endpoint_positions,
    _mini_substrate,
)


# ============================================================
# Default per-species thresholds
# ============================================================

DEFAULT_QUORUM_THRESHOLDS = {
    "tomato": 2,
    "bean":   3,
    "fern":   4,
    "pine":   5,
}


# ============================================================
# Brick 19a: SpeciesQuorumSensor
# ============================================================

class SpeciesQuorumSensor(QuorumSensor):
    """Quorum sensor with per-species thresholds.

    Species-level quorum fires when >= threshold endpoints of that
    species sense the same channel above signal_threshold within
    `window` steps.  Species observations are independent — a
    tomato observation does not count toward a pine quorum.
    """

    def __init__(self, species_quorum_thresholds=None,
                 cross_species_amplify=False, **kwargs):
        super().__init__(**kwargs)
        self.species_quorum_thresholds = (
            dict(species_quorum_thresholds)
            if species_quorum_thresholds is not None
            else dict(DEFAULT_QUORUM_THRESHOLDS)
        )
        self.cross_species_amplify = bool(cross_species_amplify)
        self._species_observations = {}     # species_name -> list of obs
        self._last_fired_by_species = {}    # (species, channel) -> step

    def _threshold_for(self, species_name):
        return self.species_quorum_thresholds.get(
            species_name, self.quorum_threshold)

    def observe_endpoint(self, step, endpoint, position, channel, sensed):
        """Species-aware observation.  Returns event dict or None."""
        if sensed < self.signal_threshold:
            return None
        species_name = endpoint.species.name
        self._species_observations.setdefault(species_name, []).append(
            (step, endpoint.id, position, channel, sensed))
        self._species_observations[species_name] = [
            o for o in self._species_observations[species_name]
            if step - o[0] <= self.window
        ]
        return self._check_species(step, species_name, channel)

    def _check_species(self, step, species_name, channel):
        threshold = self._threshold_for(species_name)
        recent = [o for o in self._species_observations.get(species_name, [])
                  if o[3] == channel]
        if len(recent) < threshold:
            return None
        distinct = sorted({o[1] for o in recent})
        if len(distinct) < threshold:
            return None
        key = (species_name, channel)
        if key in self._last_fired_by_species:
            if step - self._last_fired_by_species[key] < self.window:
                return None
        if self.region_radius is not None:
            spatial_ok = False
            for anchor in recent:
                ax, ay = anchor[2]
                nearby = {o[1] for o in recent
                          if np.hypot(o[2][0] - ax, o[2][1] - ay)
                          <= self.region_radius}
                if len(nearby) >= threshold:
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
        }
        self.quorum_events.append(event)
        self._last_fired_by_species[key] = step
        return event

    def apply_boost_species(self, event, endpoint_lookup):
        """Boost either species-matched endpoints or all endpoints
        depending on cross_species_amplify."""
        if self.cross_species_amplify:
            targets = list(endpoint_lookup.values())
        else:
            target_species = event["species"]
            targets = [ep for ep in endpoint_lookup.values()
                       if ep.species.name == target_species]
        for ep in targets:
            ep.defense_readiness = min(
                1.0, ep.defense_readiness + self.amplification_boost)

    def reset(self):
        super().reset()
        self._species_observations = {}
        self._last_fired_by_species = {}


# ============================================================
# Brick 19b: Multi-species scenario runner
# ============================================================

def run_multispecies_quorum_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None,
):
    """Same shape as Brick 18's runner, but uses observe_endpoint +
    apply_boost_species for species-aware behavior."""
    if quorum_sensor is None:
        quorum_sensor = SpeciesQuorumSensor()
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
                event = quorum_sensor.observe_endpoint(
                    step, ep, positions.get(ep.id, (0.0, 0.0)),
                    trigger_channel, sensed)
                if event:
                    quorum_sensor.apply_boost_species(event, endpoint_lookup)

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

def _make_species(name):
    """Species with high individual defense threshold so only
    quorum boosts move defense_readiness."""
    return Species(
        name=name,
        defense_sensitivity={"herbivory": 1.0},
        emission_cost={"herbivory": 0.1},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.99,
        defense_decay=0.0,
    )


def _setup_multispecies(species_list, diffusion_rate=0.5):
    n = len(species_list)
    sub = _mini_substrate(n)
    field = ProvenanceSignalField(sub, diffusion_rate=diffusion_rate,
                                  default_decay=0.0)
    endpoints = []
    for i, sp_name in enumerate(species_list):
        ep = TrustAwareEndpoint(f"E{i}", [i], _make_species(sp_name))
        ep.attach(sub)
        endpoints.append(ep)
    return sub, field, endpoints


# ============================================================
# Validation Tests
# ============================================================

def test_default_thresholds_loaded():
    """DEFAULT_QUORUM_THRESHOLDS is applied by default."""
    sensor = SpeciesQuorumSensor()
    assert sensor.species_quorum_thresholds["tomato"] == 2
    assert sensor.species_quorum_thresholds["pine"] == 5
    assert sensor._threshold_for("tomato") == 2
    assert sensor._threshold_for("pine") == 5
    assert sensor._threshold_for("unknown_species") == sensor.quorum_threshold
    print(f"  PASS defaults loaded      tomato=2 pine=5")


def test_tomato_quorum_fires_at_2():
    """3 tomatoes, signal emitted → tomato quorum fires."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato"])
    sensor = SpeciesQuorumSensor(amplification_boost=0.3)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    assert len(tomato_events) >= 1, f"tomato quorum never fired: {result['quorum_events']}"
    print(f"  PASS tomato fires         at step {tomato_events[0]['step']}, "
          f"n={tomato_events[0]['n_endpoints']}")


def test_pine_needs_5_no_fire_with_3():
    """3 pines → pine quorum never fires (threshold 5)."""
    sub, field, endpoints = _setup_multispecies(
        ["pine", "pine", "pine"])
    sensor = SpeciesQuorumSensor(amplification_boost=0.3)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert len(pine_events) == 0, f"pine fired with only 3: {pine_events}"
    print(f"  PASS pine needs 5         events=0 (only 3 pines)")


def test_pine_fires_at_5():
    """5 pines → pine quorum fires."""
    sub, field, endpoints = _setup_multispecies(
        ["pine"] * 5)
    sensor = SpeciesQuorumSensor(amplification_boost=0.3)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=20, quorum_sensor=sensor)
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert len(pine_events) >= 1, f"pine quorum never fired"
    print(f"  PASS pine fires at 5      step {pine_events[0]['step']}, "
          f"n={pine_events[0]['n_endpoints']}")


def test_tomato_pine_sequential():
    """Tomato quorum fires before pine quorum (same signal)."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato",
         "pine", "pine", "pine", "pine", "pine"])
    sensor = SpeciesQuorumSensor(amplification_boost=0.3,
                                  signal_threshold=0.01)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=25, quorum_sensor=sensor)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert tomato_events, "no tomato event"
    assert pine_events, "no pine event"
    t_tomato = tomato_events[0]["step"]
    t_pine = pine_events[0]["step"]
    assert t_pine > t_tomato, \
        f"pine ({t_pine}) did not fire after tomato ({t_tomato})"
    print(f"  PASS sequential timing    tomato@{t_tomato}, pine@{t_pine} "
          f"(Δ={t_pine - t_tomato} steps)")


def test_species_specific_boost_doesnt_bleed():
    """amplify=False: tomato quorum boosts tomato only; pine stays 0."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "pine", "pine", "pine", "pine", "pine"])
    sensor = SpeciesQuorumSensor(
        cross_species_amplify=False,
        amplification_boost=0.3, signal_threshold=0.01)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=20, quorum_sensor=sensor)
    tomatoes = [ep for ep in endpoints if ep.species.name == "tomato"]
    pines = [ep for ep in endpoints if ep.species.name == "pine"]
    t_peak = max(max(result["defense_history"][ep.id]) for ep in tomatoes)
    # In species-specific mode, when tomato fires (early), pine defense is 0
    tomato_event = [e for e in result["quorum_events"]
                    if e["species"] == "tomato"][0]
    t_step = tomato_event["step"]
    pine_defense_at_tomato_fire = max(
        result["defense_history"][ep.id][t_step - 1] for ep in pines)
    assert pine_defense_at_tomato_fire < 0.05, \
        f"pine got tomato boost: {pine_defense_at_tomato_fire}"
    print(f"  PASS no cross bleed       pine defense at tomato fire = "
          f"{pine_defense_at_tomato_fire:.2f}")


def test_cross_species_amplify_boosts_all():
    """amplify=True: tomato quorum boosts all species."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "pine", "pine", "pine", "pine", "pine"])
    sensor = SpeciesQuorumSensor(
        cross_species_amplify=True,
        amplification_boost=0.3, signal_threshold=0.01)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=20, quorum_sensor=sensor)
    tomatoes = [ep for ep in endpoints if ep.species.name == "tomato"]
    pines = [ep for ep in endpoints if ep.species.name == "pine"]
    tomato_event = [e for e in result["quorum_events"]
                    if e["species"] == "tomato"][0]
    t_step = tomato_event["step"]
    pine_defense_at_tomato_fire = max(
        result["defense_history"][ep.id][t_step - 1] for ep in pines)
    assert pine_defense_at_tomato_fire > 0.2, \
        f"pine not amplified: {pine_defense_at_tomato_fire}"
    print(f"  PASS cross-species amplify  pine at tomato fire = "
          f"{pine_defense_at_tomato_fire:.2f}")


def test_custom_thresholds():
    """Custom species_quorum_thresholds overrides defaults."""
    sub, field, endpoints = _setup_multispecies(
        ["pine", "pine", "pine"])
    sensor = SpeciesQuorumSensor(
        species_quorum_thresholds={"pine": 2},
        amplification_boost=0.3)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert len(pine_events) >= 1, "pine didn't fire with custom threshold 2"
    print(f"  PASS custom thresholds    pine@threshold 2 fires, "
          f"n={pine_events[0]['n_endpoints']}")


def test_threshold_control_never_fires():
    """Pine threshold = 99: pine never fires even with many pines."""
    sub, field, endpoints = _setup_multispecies(
        ["pine", "pine", "pine", "pine", "pine"])
    sensor = SpeciesQuorumSensor(
        species_quorum_thresholds={"pine": 99},
        amplification_boost=0.3, signal_threshold=0.01)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=15, quorum_sensor=sensor)
    assert len(result["quorum_events"]) == 0
    pines = [ep for ep in endpoints]
    peak = max(max(result["defense_history"][ep.id]) for ep in pines)
    assert peak == 0.0, f"defense rose without quorum: {peak}"
    print(f"  PASS threshold control    events=0, defense=0")


def test_kin_recognition():
    """Tomato and pine tallies are independent — a tomato doesn't
    count toward a pine quorum."""
    sub, field, endpoints = _setup_multispecies(
        ["tomato", "tomato", "tomato", "pine", "pine"])
    sensor = SpeciesQuorumSensor(amplification_boost=0.3,
                                  signal_threshold=0.01)
    result = run_multispecies_quorum_scenario(
        sub, field, endpoints, endpoints[0], "herbivory", 1.0,
        trigger_step=1, n_steps=20, quorum_sensor=sensor)
    tomato_events = [e for e in result["quorum_events"]
                     if e["species"] == "tomato"]
    pine_events = [e for e in result["quorum_events"]
                   if e["species"] == "pine"]
    assert len(tomato_events) >= 1, "tomato should fire"
    assert len(pine_events) == 0, \
        f"pine shouldn't fire with 2 tomatoes + 2 pines (threshold 5)"
    print(f"  PASS kin recognition      tomato fires, pine doesn't "
          f"(only 2 pines < 5)")


def test_determinism():
    """Same setup + sequence → same result."""
    def run():
        sub, field, endpoints = _setup_multispecies(
            ["tomato", "tomato", "tomato",
             "pine", "pine", "pine", "pine", "pine"])
        sensor = SpeciesQuorumSensor(amplification_boost=0.3,
                                      signal_threshold=0.01)
        result = run_multispecies_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 1.0,
            trigger_step=1, n_steps=20, quorum_sensor=sensor)
        return (
            len(result["quorum_events"]),
            tuple((e["species"], e["step"]) for e in result["quorum_events"]),
        )
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          events={r1}")


def test_interface_consistent():
    """Expected methods present."""
    sensor = SpeciesQuorumSensor()
    for m in ("observe_endpoint", "apply_boost_species", "reset",
              "observe", "apply_boost"):
        assert hasattr(sensor, m) and callable(getattr(sensor, m))
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 19 — Multi-Species Quorum Validation")
    print("=" * 72)
    test_default_thresholds_loaded()
    test_tomato_quorum_fires_at_2()
    test_pine_needs_5_no_fire_with_3()
    test_pine_fires_at_5()
    test_tomato_pine_sequential()
    test_species_specific_boost_doesnt_bleed()
    test_cross_species_amplify_boosts_all()
    test_custom_thresholds()
    test_threshold_control_never_fires()
    test_kin_recognition()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def _species_avg_defense(result, endpoints, species_name):
    eps = [ep for ep in endpoints if ep.species.name == species_name]
    n_steps = len(result["defense_history"][endpoints[0].id])
    return [np.mean([result["defense_history"][ep.id][t] for ep in eps])
            for t in range(n_steps)]


def demo():
    """Two panels: species-specific vs cross-species-amplify.
    Same substrate (3 tomatoes + 5 pines), same trigger."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    for ax, cross_amp in zip(axes, [False, True]):
        sub, field, endpoints = _setup_multispecies(
            ["tomato", "tomato", "tomato",
             "pine", "pine", "pine", "pine", "pine"],
            diffusion_rate=0.5)
        sensor = SpeciesQuorumSensor(
            cross_species_amplify=cross_amp,
            amplification_boost=0.3,
            signal_threshold=0.01,
            window=20)
        result = run_multispecies_quorum_scenario(
            sub, field, endpoints, endpoints[0], "herbivory", 1.0,
            trigger_step=1, n_steps=25, quorum_sensor=sensor)

        xs = list(range(len(result["defense_history"][endpoints[0].id])))
        tomato_avg = _species_avg_defense(result, endpoints, "tomato")
        pine_avg = _species_avg_defense(result, endpoints, "pine")

        ax.plot(xs, tomato_avg, lw=2, color="darkorange",
                label="tomato (threshold 2)")
        ax.plot(xs, pine_avg, lw=2, color="seagreen",
                label="pine (threshold 5)")

        for ev in result["quorum_events"]:
            color = "darkorange" if ev["species"] == "tomato" else "seagreen"
            ax.axvline(ev["step"], color=color, ls="--", alpha=0.5)

        title = ("Cross-species amplify (broadcast)"
                 if cross_amp else "Species-specific (kin recognition)")
        ax.set_title(f"{title}\n"
                     f"events: " +
                     ", ".join(f"{e['species']}@{e['step']}"
                               for e in result["quorum_events"]))
        ax.set_xlabel("step")
        ax.set_ylabel("mean defense readiness")
        ax.legend(fontsize=9)
        ax.grid(alpha=0.3)
        ax.set_ylim(-0.02, 0.7)

    plt.suptitle("Brick 19 — Multi-Species Quorum "
                 "(tomato fires early, pine fires late)",
                 fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
