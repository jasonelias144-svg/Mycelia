# Brick 16: Trust & Cost

**Wraps:** Brick 15 (subclasses SignalField with provenance); extends Brick 14 (subclasses PlantEndpoint with trust model)
**Wrapped by:** Brick 17 (Resource Exchange) — will read trust
**File:** `brick16_trust_and_cost.py`
**Status:** ✅ 15 tests passing

### Purpose

Add **trust** to the protocol layer.  Senders emit signals that propagate
through the substrate (Brick 15).  Now every signal is **attributed to
its sender** via provenance, and every receiver can compute a
**trust score** for each sender.  Effective signal = raw × trust.

Three coupled pieces:

1. **`ProvenanceSignalField`** — extends `SignalField` with per-sender
   concentration tracking.  `delivered_from(node, channel)` returns the
   sender breakdown.  Propagation attributes bulk flow to senders
   proportionally to source composition (linear diffusion + attribution).
2. **`TrustModel`** — receiver-side.  Welford stats per (sender, channel)
   drive a Bayesian-blended trust score.  Consistency = 1/(1+cv²).  Trust
   decays without reinforcement.
3. **`TrustAwareEndpoint`** — endpoint that uses `add_from` on emit and
   trust-weighted `sense`/`receive`.  Honors "costly signaling" as a
   trust-anchored interpretation: expensive senders earn credibility.

### Theoretical basis

**The Ents, formalized.**  Brick 14 made signals costly — pine pays 0.50
per unit, tomato 0.30.  Brick 16 makes signals **credible**.  A sender
that pays consistently is trusted; a sender whose output varies wildly
(the "liar" pattern) is discounted.  Same expensive signal, different
receiver responses.

**Real biology**: plant defense responses depend on whether neighbors
have historically been reliable.  A tomato that emits herbivory signals
that match real threats (consistently) is more credible than one that
emits random alarms.  Receiver-side integration is not verification of
truth — it's **statistical trust in consistency**.

**The critical limitation** (documented honestly): a *consistent liar* is
trusted by Brick 16.  Distinguishing consistency from truthfulness
requires external information (Brick 18's quorum detection, or ground-
truth verification from Brick 8 damage).  Brick 16 gives the *mechanism*
for trust; Brick 18 will add the *epistemics*.

### Interface

```python
class ProvenanceSignalField(SignalField):
    # drop-in for SignalField's 5-method interface:
    .get(agent_id, channel) -> float
    .add(agent_id, channel, delta) -> None      # UNKNOWN sender
    .set(agent_id, channel, value) -> None
    .channels_at(agent_id) -> dict
    .total_concentration() -> float
    .step(dt=1.0) -> None
    # provenance-specific:
    .add_from(sender_id, agent_id, channel, delta) -> None
    .get_from(agent_id, channel, sender_id) -> float
    .delivered_from(agent_id, channel) -> dict[sender -> conc]
    .clear() -> None

class TrustModel:
    def __init__(initial_trust=0.5, prior_weight=2.0,
                 decay_rate=0.01, min_observations=3)
    .observe(sender_id, channel, magnitude) -> None
    .trust(sender_id, channel) -> float
    .step(dt=1.0) -> None

class TrustAwareEndpoint(PlantEndpoint):
    def __init__(..., trust_model=None)
    .emit(field, channel, amount) -> bool
    .sense(field, channel) -> float
    .receive(field, channel) -> float
```

Design decisions

Decision Rationale
ProvenanceSignalField subclasses SignalField Preserves the drop-in interface; existing Brick 15 tests still pass
_provenance instead of _data Per-sender concentrations by structure. get sums across senders; add defaults to UNKNOWN sender
Bulk diffusion + proportional attribution Physically correct: signals diffuse as a bulk, provenance follows composition. Simpler than per-sender diffusion and preserves conservation
Snapshot-then-apply (inherited) Same discipline as Bricks 5 and 15: compute all bulk deltas first, then attribute and apply
Proportional attribution uses source composition If node p is 50/50 H/L and emits delta to c, c gains 0.5×delta from H and 0.5×delta from L. Signal "carries" its source's mix
UNKNOWN_SENDER for plain add Backward compatibility: Brick 15 code that uses add creates an untracked bucket. Trust model skips UNKNOWN — signals from unknown sources don't build trust
Welford online stats O(1) memory per (sender, channel), numerically stable variance. Needed for arbitrary-length training
min_observations=3 Before 3 observations, trust stays at initial — avoids over-trusting a single data point
consistency = 1 / (1 + cv²) Normalized variance score. cv²=0 → 1.0 (perfectly consistent). cv²=∞ → 0.0 (wildly inconsistent). Continuous, monotonic
Bayesian blend with prior_weight Trust = (prior_weight × initial + n × consistency) / (prior_weight + n). New senders stay near initial; experienced senders get full weight on consistency
Trust decays toward initial (not zero) "Trust has a shelf life." A sender that stops being consistent reverts to neutral, not to zero. Prevents old senders from dominating forever AND prevents a single bad observation from permanently blacklisting
TrustAwareEndpoint overrides emit to use add_from Only way to get sender attribution. Falls back to parent's add for SignalRegisters (Brick 14)
sense uses trust-weighted effective signal sum(conc[s] × trust[s]) × sensitivity. If trust_model is None or field lacks provenance, falls back to parent (raw get)
receive observes before sensing Receiver sees signal → updates trust → then interprets. Makes the loop tight: last observation informs current sense
Observe once per (sender, channel) per receive Aggregate across roots before observing — multi-root receivers don't double-count
Skip UNKNOWN observations Plain add signals don't build trust for any sender

Validation

Test Proves
test_provenance_tracks_sender emit from H → get_from(0, "herbivory", "H") == 0.5
test_provenance_unknown_bucket Plain add creates UNKNOWN sender bucket
test_provenance_two_senders H and L tracked separately at same node
test_provenance_propagates_and_attributes Signal from H at node 2 propagates to node 0, still attributed to H
test_provenance_conserves Total concentration = 1.000000 after 20 propagation steps (no decay)
test_trust_initial Unknown sender → initial_trust = 0.5
test_trust_grows_consistent 10 obs of 0.5 → trust = 0.917
test_trust_drops_inconsistent 10 obs alternating 0.01/0.99 → trust = 0.508
test_trust_decays With decay 0.1: 50 steps → 0.9 → 0.577
test_honest_vs_liar_defense Key test: honest sends 0.5 (effective 0.462, triggers defense); liar sends 0.5 (effective 0.265, no defense). Same raw magnitude, different outcome. Trust H=0.92, L=0.51
test_effective_signal_trust_weighted sense with trust 0.25 on 0.8 signal → 0.200
test_no_trust_model_fallback TrustAwareEndpoint with trust_model=None behaves like PlantEndpoint
test_substrate_unchanged Bricks 1-13 untouched after 10 propagation steps + receive
test_interface_consistent All expected methods present on all three classes
test_determinism Same observation sequence → same trust values

Key architectural properties guaranteed by the tests:

· Provenance is exact.  test_provenance_tracks_sender checks
  specific numeric values, not just "it went up."
· Conservation is physical.  test_provenance_conserves verifies
  total = 1.000000 to floating-point precision across 20 steps.
· Trust discriminates perfectly.  The key test shows identical
  magnitudes (0.5) producing 0.462 vs 0.265 effective signal.  Same
  "message", same magnitude, different receiver response.  This is
  what makes signaling costly AND credible — a properly trained
  receiver can ignore a liar's expensive signal.
· Trust is conservative with bad data.  min_observations=3 means
  a single inconsistent observation doesn't drop trust; a pattern of
  inconsistency is required.
· Trust decays gracefully.  It moves toward initial, not toward
  zero.  Old senders are forgotten, not forbidden.
· Backward compatibility.  test_no_trust_model_fallback ensures
  a TrustAwareEndpoint without a trust model behaves exactly like
  PlantEndpoint (Brick 14).  Brick 14 and 15 tests still pass.

Composition hooks

Downstream: Brick 17 (Resource Exchange) will read trust —
trades require mutual trust above a threshold.  A carbon-poor endpoint
will trade more eagerly with a trusted sender; a suspicious endpoint
will demand better terms.

Upstream: TrustAwareEndpoint consumes delivered_from (Brick 16's
ProvenanceSignalField), which requires a substrate with _edges()
(Bricks 4-12 all qualify).  No substrate is modified.

Interactions now enabled:

· Brick 10 (adaptive conductance) → propagation speed varies → arrival
  time varies → trust model sees different latency, different consistency
· Brick 11 (loops) → signal can arrive via multiple paths → trust
  model sees composite arrival; multi-path signal is more consistent
· Brick 12 (pruning) → pruned edges stop carrying signal → sender's
  effective range shrinks → distant receivers observe attenuated signal
  → trust reflects distance
· Brick 13 (edge damage) → broken edges block signal → trust in an
  affected sender drops (they seem "gone") until rerouting restores it

Experiments

1. demo() — 15 training rounds.  Honest sends 0.5 consistently;
   liar sends alternating 0.01/0.99 (same average magnitude — but
   different consistency).  Trust curves diverge.  Plot shows trust H
   climbing toward 0.92 and trust L settling near 0.51.
2. After training, swap the roles.  Have the honest sender emit
   a fake signal at a magnitude it has never used (e.g., 5.0).  Does
   trust drop?  With consistency-based trust, a single inconsistent
   observation barely affects trust (min_observations=3).  With more
   observations of the new pattern, trust drops.  Trade-off: real
   senders change; trust penalizes change.
3. Vary prior_weight — 1.0 vs 10.0.  Low → trust dominated by
   observations after ~3 rounds.  High → initial prior persists longer.
   Tune to make the trust system responsive vs stable.
4. Vary decay_rate — 0.001 (slow) vs 0.1 (fast).  Slow → trust
   persists.  Fast → only recent behavior matters.  Biological analog:
   how long is memory of "who's been reliable"?
5. Add a consistent liar.  Sender that always emits 1.0 (not
   alternating).  Trust grows to ~1.0.  Brick 16 cannot distinguish
   a consistent liar from a consistent honest sender.  This is the
   documented limitation — Brick 18 quorum detection will address it.
6. Cross with Brick 13 (edge damage) — after damage, check trust
   for senders that were near the damage.  Their signals should arrive
   weaker → trust stats lower consistency → trust drops.  Recovery is
   the reverse.  The protocol now feels the substrate.  Quantifiable
   via receiver.trust_model.trust(sender, channel) before/after damage.
