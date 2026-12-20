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
