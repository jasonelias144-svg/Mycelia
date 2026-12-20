# Brick 18: Collective Response

**Wraps:** Bricks 14–17 (final layer of the protocol cycle)
**Wrapped by:** nothing — closes the cycle
**File:** `brick18_collective_response.py`
**Status:** ✅ 13 tests passing

### Purpose

Close the protocol cycle with the emergent collective property:
**group defense**.  When enough endpoints sense the same signal above
a threshold within a time window, a **quorum event** fires and all
participants receive a **collective defense boost** — stronger than
what any individual endpoint could produce from sensing alone.

Plus: **protocol metrics** — delivery ratio, mean latency, energy
per delivery.  The communication analogue of Brick 7's benchmark
suite.

### Theoretical basis

**Group defense response** in real common mycorrhizal networks:
connected plants activate defense genes within 24h (tomato) to 6h
(legumes) when one is attacked.  The mechanism is *collective* —
one plant raises the alarm, neighbors respond, and the response
propagates faster than any individual could produce alone.

**The emergent claim**: a weak signal that fails to trigger any
individual response can still trigger a **collective response** when
enough endpoints sense it.  This is *quorum sensing* — a well-known
phenomenon in bacteria (and the folk analog is crowdsourcing).  Our
architecture instantiates it: the same 0.8 herbivory signal that
E1–E3 each fail to defend against individually becomes a collective
defense when ≥3 of them sense it in the same window.

### Interface

```python
class QuorumSensor:
    def __init__(quorum_threshold=3, signal_threshold=0.15,
                 window=20, region_radius=None, amplification_boost=0.3)
    .observe(step, endpoint_id, position, channel, sensed) -> event or None
    .apply_boost(event, endpoint_lookup) -> None
    .reset() -> None
    # state:
    .quorum_events  # list of fired events
    ._observations  # internal (recent sensings)

class ProtocolMetrics:
    def __init__(delivery_window=30)
    .record_emission(step, sender, channel, amount, cost, roots) -> idx
    .record_sense(step, receiver, channel, sensed) -> idx or None
    .summary() -> dict{
        n_emissions, n_delivered, delivery_ratio,
        mean_latency, total_energy, energy_per_delivery
    }

run_collective_defense_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None) -> dict
