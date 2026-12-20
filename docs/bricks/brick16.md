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
