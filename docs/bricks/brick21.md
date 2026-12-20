# Brick 21: Quorum Amplification

**Wraps:** Brick 19 (subclasses SpeciesQuorumSensor → AmplificationQuorumSensor)
**Wrapped by:** Brick 22 (Damage + Quorum) — will read cascade events
**File:** `brick21_quorum_amplification.py`
**Status:** ✅ 12 tests passing

### Purpose

Close the protocol extension cycle with two mechanisms that turn
quorum into a self-amplifying collective response:

1. **Weighted counting** — partner weight computed from
   `PricingLedger.rate_history` (Brick 20).  Reliable partners count
   as up to 2.0 toward quorum.  Trusted partners fire with fewer
   observations.
2. **Cascade** — a species fire emits a `"cascade"` signal from each
   participant.  Observing cascade reduces *other* species' quorum
   thresholds for a window (`cascade_duration` steps, by factor
   `cascade_threshold_factor`).  Tomato fires → cascade arrives →
   pine threshold drops → pine fires with fewer pines.

### Theoretical basis

**Trust as weight** — the economic relationship from Brick 20 feeds
back into the collective mechanism.  A sender you've been trading
with for many rounds at fair rates is worth more than a stranger
when it comes to "how many alarms count as enough."  Not designed
as a rule; emerges from routing rate_history through a weighted-sum
threshold.

**Cascade** — biologically, group defense isn't instantaneous across
species.  One species fires, its signal (defense chemicals, alarm
pheromones) spreads, other species respond by *lowering their own
threshold* (defense priming).  Brick 21 models this: cascade is not
a direct trigger — it's a threshold modulator.  Other species still
need enough of *their own* to fire, but the bar is now lower.

**The Ents, economically amplified**: pine (threshold 5, high
emission cost, slow trust) fires *only* if something else fires
first and reduces its threshold via cascade.  Tomato (threshold 2,
cheap emission, fast trust) fires early — its cascade then wakes the
slow species.  **The colony has a defense hierarchy**: fast species
alert slow species.  No brick declares this — it emerges from
thresholds + cascade.

### Interface

```python
def compute_partner_weight(ledger, endpoint_id, rate_penalty=1.0, bonus=1.0)
    # returns weight in [1.0, 1.0 + bonus]
    # reads ledger.rate_history[endpoint_id] (list of rates applied)
    # reliability = clamp(1 - (mean_rate - 1) / rate_penalty, 0, 1)
    # weight = 1.0 + bonus * reliability

class AmplificationQuorumSensor(SpeciesQuorumSensor):
    def __init__(*, cascade_enabled=True, cascade_channel="cascade",
                 cascade_amount=0.3, cascade_threshold_factor=0.7,
                 cascade_duration=20, min_distinct_endpoints=1,
                 **kwargs)
    # inherited from Brick 19: observe_endpoint, apply_boost_species,
    #   reset, quorum_events, cascade_events (new)
    # new methods:
    .set_partner_weight(endpoint_id, weight) -> None
    .clear_partner_weights() -> None
    .mark_cascade_observed(step, endpoint) -> None
    ._threshold_for(species_name, step=None) -> float (cascade-aware)
    ._check_species(step, species_name, channel) -> event or None
    # new state:
    .partner_weights         # dict endpoint_id -> weight
    .cascade_events          # list of dicts
    ._cascade_reduced_until  # dict species_name -> step

def run_amplified_quorum_scenario(
    substrate, field, endpoints,
    trigger_endpoint, trigger_channel, trigger_amount,
    trigger_step=1, n_steps=40,
    quorum_sensor=None, metrics=None,
    ledger=None, rate_penalty=1.0, reliability_bonus=1.0)
    # same return shape as Brick 19's runner + "cascade_events"
```

Design decisions

Decision Rationale
compute_partner_weight as module-level function Pure: takes ledger + endpoint ID, returns weight.  Easy to test in isolation
Weight from rate_history mean Ledger tracks rates applied per proposer (Brick 20).  Mean → reliability → weight.  No trust model lookup needed — rate history IS the trust evidence for this purpose
Weight in [1.0, 2.0] Bonus=1.0 default.  Trusted partner counts as 2 strangers.  Higher bonus possible if desired; lower bonus = subtle effect
Threshold applied to WEIGHTED SUM Replace len(distinct) >= threshold with sum(weights) >= threshold.  Backward compat: all weights 1.0 → sum ≡ count
min_distinct_endpoints=1 New safety guard.  Prevents a single very-trusted endpoint (weight 2.0) from firing threshold 2.0 alone.  Set to 1 by default (allows it); set to 2 for stricter behavior
Cascade reduces threshold, not boosts signal Threshold modulation is cleaner: pine still needs its own observations, but the bar is lower.  Biologically: defense priming reduces response latency, not the stimulus
Cascade detection via field.get(r, cascade_channel) > 0 Direct field read, not through receive.  receive uses species sensitivities; cascade is a separate channel.  Field read is the natural detector
Cascade emitted from each participant Each endpoint that contributed to the quorum emits a cascade signal from its root.  More endpoints → stronger cascade (more emit).  Matches collective "broadcast" biology
Cascade duration > window Cascade duration 20+ means it persists past the current fire window.  Ensures cascade has time to propagate + another species to observe + fire before cascade expires
cascade_threshold_factor=0.7 30% threshold reduction.  With 4 pines (threshold 5), 4*1.0 = 4.0 < 5 normal, but ≥ 3.5 reduced → fires.  Tunable factor for different sensitivities
Cascade skips the firing species for other_species in species_quorum_thresholds: if other_species != species_name — the firing species doesn't reduce its own threshold.  Otherwise cooldown + self-cascade → immediate refire (bad)
rate_history optional compute_partner_weight handles missing rate_history attribute gracefully (returns 1.0).  Allows using TradeLedger (Brick 17) without pricing
Runner auto-populates weights from ledger If ledger passed to runner, weights computed and set automatically.  Explicit set_partner_weight still available for manual control (tests use it)

Validation

Test Proves
test_partner_weight_from_history Exact math: A=1.95 (rate 1.05, penalty 1.0), B=1.50, C=1.08
test_partner_weight_no_history Unknown endpoint → weight 1.0
test_partner_weight_zero_penalty rate_penalty=0 → weight = 1 + bonus = 2.0 (max)
test_trusted_partner_fires_alone Key test: trusted (weight 2.0) fires at step 1 with n=1; stranger fires at step 2 with n=2
test_trusted_partner_fires_earlier_than_stranger Same scenario, timing comparison: trusted @1 < stranger @2
test_cascade_reduces_threshold Key test: tomato fires @2, cascade arrives, pine fires @8 (threshold 5 → 3.5, 4 pines suffice)
test_cascade_disabled_pine_doesnt_fire Control: cascade OFF → 4 pines < 5 threshold, pine never fires
test_cascade_emits_signal Cascade signal observable in field: total ~0.9 (3 participants × 0.3)
test_cascade_requires_species_fire No fire → no cascade.  Isolation test
test_backward_compat_no_weights All weights 1.0 + cascade disabled → behaves identically to Brick 19 (n_endpoints=2 for threshold 2)
test_determinism Same setup → identical events
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Weighting is exact.  Weight computation verified to 1e-9 precision
  (1.95, 1.50, 1.08).  No approximations.
· Timing difference is measurable.  Trusted partner fires at step 1
  vs stranger at step 2 — one step ahead.  With 2 endpoints, this is
  the tightest possible gap.  The difference would be larger with
  more endpoints.
· Cascade is real.  Pine doesn't fire in cascade-OFF (4 pines < 5
  threshold), fires in cascade-ON (4 pines ≥ 3.5 threshold).  The
  threshold reduction is the load-bearing mechanism.
· Cascade is only triggered by species fire.  No fire → no cascade.
  Isolation verified.
· Backward compatible.  All weights 1.0 + cascade disabled →
  identical to Brick 19 (n_endpoints=2 fires at threshold 2).

Composition hooks

Downstream: Brick 22 (Damage + Quorum) will use cascade events +
quorum events to analyze how substrate damage affects collective
response.  When substrate is damaged (Brick 13), cascade signals may
not propagate → other species never wake → collective defense fails.

Upstream: AmplificationQuorumSensor consumes:

· Brick 19's SpeciesQuorumSensor (via inheritance)
· Brick 20's PricingLedger.rate_history (via compute_partner_weight)
· Brick 18's _mini_substrate, _compute_endpoint_positions
· Brick 17's TradeLedger (for basic ledger support)

Cross-brick interactions now enabled:

· Brick 20 (trust-gated trade) → rate_history → weight → quorum
  timing.  Trade history affects collective response.  A colony
  with well-established trade relationships fires quorums faster than
  a colony of strangers.
· Brick 19 (species thresholds) → each species' threshold can be
  reduced by cascade.  Pine (threshold 5) → 3.5 after tomato cascade.
· Brick 18 (metrics) → delivery_ratio + latency now measurable
  for cascade signals too (via ProtocolMetrics if extended)
· Brick 13 (edge damage) → if substrate has broken edges, cascade
  signal may not propagate → other species never wake.  Substrate
  damage → cascade failure → no collective defense.

Experiments

1. demo() — two panels:
   · Left: weighted vs unweighted 2-tomato scenario.  Trusted fires at
     step 1; unweighted at step 2.  Vertical lines mark fires.
   · Right: cascade enabled vs disabled, 3 tomatoes + 4 pines.  Pine
     defense: OFF → stays 0; ON → spikes at step ~8.
2. Increase reliability_bonus to 2.0.  Trusted partner weight
   becomes 3.0.  Threshold 2.0 is easily exceeded by a single trusted
   partner.  Even threshold 5 can be met with 2 trusted partners.
   Trust effect scales with bonus.
3. Set cascade_threshold_factor=0.5.  Half thresholds.  Pine
   needs only 2.5 weighted pines (2.5 pines < 4).  Fires much faster.
   Cascade effect scales with factor.
4. Set cascade_duration=5.  Cascade expires quickly.  Pine must
   fire within 5 steps of cascade arrival.  If pine is far (slow
   propagation), may not fire in time.  Cascade is time-limited
   alert.
5. Chain cascade: 3 tomatoes + 3 beans + 3 pines.  Tomato fires →
   cascade → bean threshold reduced (3 → 2.1) → bean fires → cascade
   → pine threshold reduced (5 → 3.5) → pine fires.  Multi-step
   cascade chain.  Each species wakes the next.
6. Combine with Brick 13 (edge damage): after tomato fires, break
   an edge between tomatoes and pines.  Cascade cannot propagate.
   Pine never fires.  Substrate damage blocks collective defense.
   This is the final cross-brick interaction — the "damage" brick
   meets the "collective" brick and reveals a vulnerability.
7. Compare full protocol scenarios: run run_amplified_quorum_scenario
   with the FULL stack — Brick 17 trade (to build rate_history),
   Brick 20 pricing, Brick 21 cascade.  Scenario: multiple rounds of
   trade followed by an attack.  Expected: colonies that traded many
   times fire quorums faster than fresh colonies.  The economic
   history becomes collective memory.
8. Asymmetric trust + cascade: only some endpoints have high
   weight (trusted), others low.  Test: does the presence of ONE
   trusted partner (weight 2.0) change fire timing even with mixed
   crew?  Quantifies "trust anchoring."
