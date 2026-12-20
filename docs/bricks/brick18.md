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
```

Design decisions

Decision Rationale
Distinct endpoints for quorum count Repeated observations by the same endpoint don't inflate the count.  Biologically: "3 endpoints agree" is different from "1 endpoint noticed 3 times"
window parameter for recency Observations older than window steps are pruned.  Signal must be currently present in enough endpoints
Cooldown (last_fired) Prevents refiring immediately.  Quorum has a refractory period
Spatial quorum optional region_radius=None → global quorum (whole-colony alert).  region_radius=X → localized quorum (region-specific defense)
amplification_boost is a scalar Applied to defense_readiness of all participants, capped at 1.0.  Simple, interpretable, effective
apply_boost uses endpoint_lookup Passes the dict of endpoints; quorum doesn't need to know endpoint internals
Metrics separate from sensor Metrics measures delivery (did the signal reach a receiver?).  Sensor measures collective response (did enough endpoints sense it?).  Different but complementary
Delivery is binary per emission "Did this emission reach at least one other endpoint?"  Composable with latency (when did it reach?), energy (what did it cost to reach?)
Latency in steps Not wall-clock time.  Simpler, deterministic, comparable across scenarios
record_sense matches earliest undelivered emission Attribution is simple but consistent.  If multiple emissions are in flight, the first undelivered one gets matched
energy_per_delivery = delivered cost / n_delivered Average cost of a successful delivery.  Undelivered emissions don't drag the average down — the metric measures efficiency of what got through
Runner doesn't reset between scenarios State (trust, field, endpoint defense) accumulates.  Realistic; matches how physical networks work
trigger_step explicit Trigger happens at a specific step, not immediately.  Allows "pre-conditioning" of trust before the alarm

Validation

Test Proves
test_quorum_fires_on_threshold ≥3 distinct endpoints sensing ≥ threshold → quorum fires.  Event records participants + step
test_quorum_below_threshold_no_fire Only 2 endpoints observe → no firing.  Quorum is genuinely gated
test_quorum_boost_applied Quorum firing raises defense_readiness of participants above 0.2
test_quorum_cooldown 1 firing in 30 steps with window=20 (refractory period works)
test_quorum_spatial With region_radius=10: 3 far-apart endpoints → no quorum.  3 clustered → quorum fires
test_metrics_delivery_ratio 1 emission + 1 delivery → ratio 1.0.  n_delivered == 1
test_metrics_no_delivery 0 propagation rate → ratio 0.0, n_delivered == 0
test_metrics_latency Mean latency ≥ 1 step
test_metrics_energy_per_delivery Exact numerical: 0.5 × 0.1 cost / 1 delivery = 0.05
test_emergent_collective_defense Key test: received_history empty for E1–E3 (individual fails), but defense_readiness peaks > 0.2 (quorum succeeds).  The emergent property is provable
test_individual_alone_fails Same scenario, quorum_threshold=99 → defense_readiness stays 0.  Control proves the property is genuinely emergent
test_interface_consistent All expected methods on all classes
test_determinism Same scenario → same quorum count, step, delivery ratio

Key architectural properties guaranteed by the tests:

· Quorum is genuinely a collective phenomenon. test_emergent_collective_defense
  verifies that individuals fail (received_history == 0) while the
  aggregate succeeds (defense_readiness > 0.2).  No endpoint could
  have defended alone.
· The control fails. test_individual_alone_fails runs the exact
  same scenario with quorum disabled (quorum_threshold=99) and gets
  defense_readiness = 0 for E1–E3.  The emergent property vanishes
  when the collective mechanism is removed.  This is the falsifiable
  claim.
· Metrics are exact. test_metrics_energy_per_delivery checks
  0.05 to 1e-9 precision, not "approximately".
· Spatial quorum works. test_quorum_spatial verifies that
  region_radius genuinely constrains quorum to spatially-local
  endpoints.
· Deterministic. Same inputs → same outputs.

Composition hooks

Downstream: nothing — Brick 18 closes the cycle.  Future bricks
(Brick 19+, if any) would extend the protocol — e.g., multi-species
quorum, quorum-driven trade policy changes, adaptive trust from
quorum events.

Upstream: run_collective_defense_scenario consumes:

· substrate (any Brick 1–13 variant) — for endpoint positions
· field (Brick 15 or 16) — for signal propagation
· endpoints (Brick 14, 16, or 17) — for emission + sensing
· trigger_endpoint.emit (Brick 14's costly signaling)
· endpoint.receive (Brick 14 or 16's interpretation)

The brick never modifies Bricks 14–17 — it's a purely additive
layer.

Interactions now enabled (cross-brick emergent effects):

· Brick 10 (adaptive conductance) → high-conductance paths deliver
  signals faster → quorum fires sooner → collective response is faster
· Brick 11 (loops) → redundant paths ensure quorum can fire even
  if one path is congested → more reliable collective response
· Brick 12 (pruning) → pruned edges might delay quorum firing;
  the collective response depends on which paths survive
· Brick 13 (edge damage) → broken edges can prevent quorum
  firing (signal never reaches enough endpoints) → damage breaks
  the collective response
· Brick 16 (trust) → low-trust signals might not meet quorum
  threshold (trust-weighted sensing) → quorum is trust-gated
· Brick 17 (trade) → high trade activity could optionally
  strengthen quorum thresholds (future extension)

Experiments

1. demo() — two side-by-side scenarios, same substrate, same
   trigger, quorum enabled vs disabled.  Left panel: defense stays
   at 0 for E1–E3 (individual fails).  Right panel: quorum fires at
   step ~4–5, all endpoints spike to defense 0.3.  The visual
   contrast is the emergent property.
2. Vary amplification_boost: 0.1, 0.3, 0.6.  Stronger boost →
   longer-lived defense readiness.  But also → faster individual
   response → less clear "emergent" story.  Balance: pick a boost
   that doesn't itself cross individual thresholds.
3. Vary quorum_threshold: 2, 3, 4, 5.  Lower → quorum fires
   easier, faster.  Higher → fires later, might not fire at all.  The
   threshold is the system's "suspicion dial."
4. Vary window: 5, 20, 100.  Short window → only simultaneous
   sensing counts.  Long window → sequential sensing can accumulate.
   Biological interpretation: how long do endpoints "remember" an
   alarm?
5. Vary region_radius: none, 30, 10, 5.  None → global quorum.
   Small radius → only locally-clustered endpoints can fire together.
   This is the spatial-resolution dial of collective response.
6. Trigger with a moving signal — emit at root 0, then emit at
   root 1 five steps later.  Quorum might fire at a different time
   based on which endpoints observe first.  Tests that the timing
   of quorum is genuinely emergent, not scripted.
7. Combine with Brick 13 (edge damage): after training trust (or
   not), break an edge, then trigger.  Verify quorum takes longer to
   fire (or doesn't fire).  Communication fails → collective
   response fails.  This is the "damage hits the group" case.
8. Trust-gated quorum — set up a scenario where a low-trust
   sender's signal is sensed at lower effective magnitude due to
   trust weighting.  If it doesn't meet signal_threshold, quorum
   might not fire even though the raw signal was sufficient.  Trust
   gates collective response — the "untrusted alarm" doesn't wake
   the crowd.
9. Multi-channel quorum — run QuorumSensor on two channels
   simultaneously (herbivory and quorum).  Does a quorum on herbivory
   trigger a quorum on the quorum channel (relay)?  This is the
   amplification loop: one quorum raises defense → raises more
   quorum → cascades.  Future brick territory, but worth prototyping.
