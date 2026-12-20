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
```

Design decisions

Decision Rationale
Subclass QuorumSensor, don't modify it Preserves Brick 18 interface; SpeciesQuorumSensor adds methods without breaking existing tests
Separate observe_endpoint (not overriding observe) Backward compatibility: old code paths using observe(step, ep_id, ...) still work (falling back to non-species-aware). New runner uses observe_endpoint(step, ep, ...)
Species tally via endpoint.species.name The species is the lookup key. The Species object doesn't need a quorum_threshold field — the sensor owns the thresholds dict
DEFAULT_QUORUM_THRESHOLDS in brick 19, not Species Keeps Brick 14's Species dataclass unchanged. Species from any source can be used; thresholds are configured at the sensor
Fallback to self.quorum_threshold Unknown species get the sensor's default threshold. Graceful degradation
Cooldown keyed by (species, channel) Each species has its own cooldown. Tomato fires → tomato cooldown starts. Pine can still fire (different key). Prevents species from blocking each other
cross_species_amplify is a sensor-level flag Simple toggle; doesn't require per-species config. Off by default (species-specific is more biologically grounded)
Kin recognition default Observations of species X only count toward X's quorum. Same signal, independent tallies
apply_boost_species falls back gracefully When amplify=True, all endpoints get boosted (broadcast). When amplify=False, only species-matched endpoints. Both are correct behavior for their mode
_check_species mirrors parent's _check Same logic: threshold check, distinct-endpoint count, cooldown, optional spatial constraint. Just applied per species
No species-aware apply_boost override apply_boost_species is separate. The parent's apply_boost (non-species-aware) still works for backward compat, boosts all listed endpoints. Runner only uses species-aware version

Validation

Test Proves
test_default_thresholds_loaded DEFAULT_QUORUM_THRESHOLDS is applied: tomato=2, pine=5, unknown→default
test_tomato_quorum_fires_at_2 3 tomatoes, signal → tomato quorum fires. Event records species="tomato", n_endpoints=2
test_pine_needs_5_no_fire_with_3 3 pines → pine quorum never fires (threshold 5)
test_pine_fires_at_5 5 pines → pine quorum fires
test_tomato_pine_sequential Key test: same signal, tomato fires early, pine fires later. Δ ≥ 1 step
test_species_specific_boost_doesnt_bleed Key test: amplify=False, pine defense = 0 when tomato fires
test_cross_species_amplify_boosts_all Key test: amplify=True, pine defense > 0.2 when tomato fires
test_custom_thresholds Custom thresholds override defaults ({"pine": 2} → pine fires at 2)
test_threshold_control_never_fires Control: threshold 99 → no fires, no defense
test_kin_recognition Tomato + 2 pines → tomato fires, pine doesn't (2 < 5)
test_determinism Same setup → identical quorum events
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Species fire at different times. test_tomato_pine_sequential
  is the emergent property: same signal, tomato quorum fires at step 2,
  pine quorum fires at step ~8 (Δ ≥ 1 verified).  The staggered
  collective defense is emergent from species thresholds.
· Kin recognition works. test_kin_recognition verifies species
  tallies are independent.  Tomato observations don't count toward
  pine quorum.  Each species' threshold applies to its own kind.
· cross_species_amplify is a clear toggle. Two tests check the
  same setup with cross_species_amplify=False vs True.  Pine
  defense at tomato-fire-step: 0.00 vs 0.30.  The flag genuinely
  controls whether tomato quorum broadcasts or stays local.
· Custom thresholds override defaults. test_custom_thresholds
  shows {"pine": 2} makes pine fire with 2 pines.
· Determinism. Same inputs → same events.

Composition hooks

Downstream: Brick 20 (Trust-Gated Trade) will read trade activity
and trust.  Species thresholds might modulate trade behavior in a
future extension (e.g., pine waits for more evidence before trading).

Upstream: SpeciesQuorumSensor consumes the same inputs as
Brick 18's QuorumSensor (endpoint positions, signal readings,
endpoint objects).  No substrate modification.

Cross-brick interactions now enabled:

· Brick 16 (trust) → trust-weighted sensing means low-trust
  signals may fail to reach signal_threshold.  Combined with species
  thresholds, a "trusted tomato" fires sooner than an "untrusted
  tomato" even with the same raw signal.
· Brick 17 (trade) → trade activity could serve as a proxy for
  quorum (if enough trades happen, that's a kind of signal).  Not
  implemented yet, but the ledger's completed_trades is available.
· Brick 10–13 (substrate) → substrate topology affects signal
  arrival time → affects which endpoint reaches threshold first →
  affects quorum firing time.  The species' "speed" is not just
  its threshold but its position in the conductance landscape.

Experiments

1. demo() — 3 tomatoes + 5 pines, same substrate, same trigger.
   Left: species-specific (amplify=False).  Tomato defense rises at
   step ~2; pine defense rises at step ~8.  Vertical lines mark the
   two quorum events.  Right: amplify=True.  Both tomato AND pine
   rise at step ~2 (tomato quorum broadcasts); pine rises again at
   step ~8 (pine quorum fires).  The visual contrast between
   panels is the emergent species-specific timing.
2. Reverse the trigger — instead of tomato emitting, have pine
   emit.  Does pine's alarm fire tomato quorum first or pine's?
   Depends on propagation order (who is closer to the emitter
   spatially) and threshold.  Interesting emergent property when
   the trigger species has the higher threshold.
3. Spatial quorum (region_radius=30) — check that quorum only
   fires when endpoints are spatially clustered.  A dispersed colony
   might not fire even with enough endpoints.  Test with clustered
   vs dispersed species placement.
4. Mixed species chain — arrange endpoints so tomato at one end
   and pine at the other.  Signal from center.  Propagation reaches
   both species with similar timing; only threshold determines firing.
   Isolates the "threshold" contribution.
5. Add a "bean" species (quorum_threshold=3) to the demo.
   Three-way demo: tomato fires at 2 (early), bean at 3 (mid), pine
   at 5 (late).  Three-phase collective defense.  Shows the hierarchy
   explicitly.
6. Combine with trust (Brick 16) — set up a scenario where a
   known liar emits the signal.  Trust weighting may drop the
   "sensed" value below signal_threshold for some endpoints → they
   don't count toward quorum → quorum fires later or not at all.
   Trust gates collective response.
7. Combine with trade (Brick 17) — trigger a quorum after several
   successful trades.  Does trade history affect trust → affect
   quorum timing?  Optional but interesting cross-layer test.
