# Brick 19: Multi-Species Quorum

**Wraps:** Brick 18 (subclasses QuorumSensor → SpeciesQuorumSensor)
**Wrapped by:** Brick 20 (Trust-Gated Trade) — will read trade activity
**File:** `brick19_multispecies_quorum.py`
**Status:** ✅ 12 tests passing

### Purpose

Extend Brick 18's collective response with **species-specific
thresholds**.  Each species has its own quorum threshold — tomato
needs 2 of its kind, pine needs 5 — so the same signal fires
quorums at **different times** for different species.

Species quorum is **kin-recognition-gated**: a tomato's observation
does not count toward a pine quorum.  Each species' tally is
independent.  When species S's quorum fires, the boost is either
applied only to S's endpoints (default) or to all endpoints
(`cross_species_amplify=True`, broadcast).

### Theoretical basis

**Cross-species group defense** in real CMNs: a tomato's alarm
activates defense genes in *nearby tomatoes* faster than in distant
ones; a pine's slower physiology means its response window is longer.
Species vary in their readiness to respond — **the threshold IS the
species' character**.

**The Ents, quantified**: pine threshold 5, fern 4, bean 3, tomato 2.
Pine needs more of its own kind to agree before firing.  Slow,
deliberate, hard to rouse.  Tomato fires with 2.  Fast, reactive,
vocal.

**Kin recognition**: biologically, plants often respond more strongly
to signals from conspecifics (relatives).  Brick 19 models this as
"observations from other species don't count toward your quorum" —
the receiver's species determines what *kinds* of neighbors can
cause it to fire.

### Interface

```python
class SpeciesQuorumSensor(QuorumSensor):
    def __init__(species_quorum_thresholds=None,
                 cross_species_amplify=False, **kwargs)
    # inherited from Brick 18: observe, apply_boost, reset, window,
    #                          signal_threshold, amplification_boost
    # new species-aware methods:
    .observe_endpoint(step, endpoint, position, channel, sensed)
        # uses endpoint.species.name for tallying
        # returns event dict or None
    .apply_boost_species(event, endpoint_lookup)
        # species-specific or broadcast depending on cross_species_amplify
    ._threshold_for(species_name) -> int
    ._check_species(step, species_name, channel) -> event or None

DEFAULT_QUORUM_THRESHOLDS = {
    "tomato": 2, "bean": 3, "fern": 4, "pine": 5,
}

run_multispecies_quorum_scenario(...)
    # same signature as Brick 18's runner; uses species-aware sensor
