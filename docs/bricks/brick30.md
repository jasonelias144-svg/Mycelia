# Brick 30: Protocol Serialization

**Wraps:** Brick 27 (subclasses Spore → ProtocolSpore); consumes Brick 16 (TrustModel)
**Wrapped by:** nothing — closes the spore cycle
**File:** `brick30_protocol_serialization.py`
**Status:** ✅ 15 tests passing

### Purpose

Extend spores to carry **protocol-layer state** — specifically,
`TrustModel.trust_scores` (Brick 16).  A spore from a colony with
established trust relationships inherits those relationships into
its child.

**The three inheritance modes now available**:

| Brick | Inheritance type | What's carried |
|---|---|---|
| 27 | Individual memory (bias, priming) | "How to act" |
| 28 | Cluster aggregate memory | "Collective behavior" |
| 29 | (Selection — not inheritance but evolution) | "Which variants survive" |
| 30 | Protocol-layer state (trust_scores) | "Who to trust" |

Brick 30 closes the spore cycle by making *social knowledge* heritable.

### Emergent property

**Social Lamarckian inheritance**: The child doesn't just inherit "how
to act" (bias) — it inherits "who to trust" (trust_scores).  A
colony's accumulated reputation relationships travel through its
spores.  A child germinated in a new ecosystem starts with its parent's
trust in old trading partners — it doesn't have to re-earn trust from
scratch.

**Why this is genuinely novel**: Biological spores carry DNA only
(genetic).  Brick 27 added Lamarckian inheritance (learned bias).
Brick 30 adds *social* Lamarckian inheritance — not just "I learned
to move this way" but "I learned to trust this sender."  Trust becomes
a heritable trait, not just a per-agent learned state.

### Interface

```python
def serialize_trust_scores(trust_model) -> dict[tuple, float]
def apply_trust_scores(trust_model, trust_scores) -> None

class ProtocolSpore(Spore):
    def __init__(*args, trust_scores=None, **kwargs)
    .trust_scores -> dict[tuple, float]
    @classmethod
    .from_mem_and_endpoint(mem, endpoint, x, y, species,
                            mutation_rate, cost, dormant, force)
        # returns ProtocolSpore or None
        # captures mem's bias/priming AND endpoint's trust_scores
    .apply_trust_to(trust_model) -> None
        # restores this spore's trust_scores into a TrustModel

def germinate_with_trust(spore, endpoint_id, roots, species,
                          endpoint_class=TrustAwareEndpoint,
                          trust_model=None,
                          initial_energy=0.5, noise=0.02,
                          speed=0.5, heading=0.0, **endpoint_kwargs)
    # returns (mem, endpoint) or (None, None) if germination fails
