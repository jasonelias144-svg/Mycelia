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
```

Design decisions

Decision Rationale
ProtocolSpore(Spore) subclass Preserves Brick 27 behavior. Only adds trust_scores field
Only trust_scores serialized, not stats stats is Welford evidence (n, mean, m2).  Carrying stats would give the child "precise evidence" it didn't experience.  trust_scores is the belief, which is what reputation is
trust_scores dict copied, not referenced Immutability — mutating one shouldn't affect the other.  Verified by test_serialize_trust_scores
from_mem_and_endpoint takes both objects The spore captures both mem's bias AND endpoint's trust — clean unified entry point.  sporulate() (Brick 27) still available for mem-only spores
apply_trust_to overwrites existing trust_scores Child's trust defaults are initial_trust; inherited values override.  Existing entries at same keys are overwritten (child trusts what parent trusted)
germinate_with_trust creates BOTH mem AND endpoint Endpoint needs a trust_model; inheriting requires creating one.  Helper handles the full flow
Plain Spore doesn't have trust_scores germinate_with_trust checks isinstance(spore, ProtocolSpore) and skips trust application for plain spores.  Backward compat
Trust decays naturally via TrustModel.step() No special decay logic in spore.  Once inherited, trust decays at TrustModel.decay_rate rate.  Verified by test_inherited_trust_decays
Child's TrustModel is independent of parent's Copy is made at germination.  Modifying child's trust doesn't affect parent's (verified by test_child_trust_independent_of_parent)
Spore itself doesn't decay trust during dormancy Spore.step() ages viability but not trust_scores.  Trust is "frozen" in the spore.  Once germinated, TrustModel.step() begins decaying it
Mutation (Brick 27's mutate) does NOT touch trust_scores Mutation is for behavioral state (bias, priming).  Trust mutation would be a different concept (reputation drift).  Future brick candidate
No cross-species trust trust_scores is keyed by (sender_id, channel) — species-agnostic.  If the sender ID doesn't exist in the new ecosystem, trust is dormant but harmless
No cluster trust in Brick 30 Cluster-level trust (Brick 25's cluster trade) is separate.  Brick 30 carries per-sender trust.  Cluster trust inheritance would be a Brick 31+ extension

Validation

Test Proves
test_serialize_trust_scores Copy semantics: mutating copy doesn't affect original
test_apply_trust_scores Restores trust_scores dict into a TrustModel
test_protocol_spore_from_mem_and_endpoint Both bias/priming (from mem) and trust_scores (from endpoint) captured
test_protocol_spore_requires_energy Insufficient energy → None; force=True bypasses
test_protocol_spore_costs_energy Parent energy drops by exact cost (0.9 → 0.6)
test_apply_trust_to_fresh_model Inherited trust shows up in fresh TrustModel
test_apply_trust_overwrites Existing trust_scores at same keys overwritten; other keys preserved
test_germinate_with_trust Full flow: spore → child mem + endpoint with inherited trust
test_germinate_non_protocol_spore Plain Spore → empty TrustModel (backward compat)
test_inherited_trust_affects_effective_signal Key test: child with inherited trust 0.9 in "A" senses 0.45 effective signal; naive child senses 0.25
test_inherited_trust_decays After 50 steps, trust 0.9 → 0.577 via TrustModel.step
test_child_trust_independent_of_parent Modifying child's trust doesn't affect parent's or spore's
test_multiple_trust_entries_preserved All 5 (sender, channel) pairs survive
test_determinism Same setup → same spore state
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Serialization is exact.  test_serialize_trust_scores verifies
  the dict copy.  Mutations to the copy don't affect the original.
· Trust genuinely affects behavior.  test_inherited_trust_affects_effective_signal
  shows inherited trust 0.9 produces 0.45 effective signal vs 0.25 for
  naive — the difference is behaviorally meaningful, not just storage.
· Trust decays.  test_inherited_trust_decays verifies the natural
  decay: 0.9 → 0.577 in 50 steps.  Inherited trust isn't permanent.
· Isolation.  test_child_trust_independent_of_parent verifies
  parent and child trust are independent after germination.
· Backward compatible.  Plain Spore → empty trust_scores.  No
  regression for Bricks 27–29.

Composition hooks

Downstream: nothing — closes the spore cycle.  All inheritance
modes (individual, cluster, protocol) are now available.

Upstream: ProtocolSpore consumes:

· StructuralMemory (Brick 3) for bias/priming
· TrustModel (Brick 16) for trust_scores
· Spore (Brick 27) as base class

Cross-brick interactions now enabled:

· Brick 16 (trust) → trust becomes heritable.  Reputation travels
  across generations.
· Brick 20 (pricing) → a child with inherited trust pays better
  rates with old partners (via rate = 1 + (1-trust) * penalty)
· Brick 21 (quorum) → inherited trust feeds compute_partner_weight
  → the child's quorum fires faster with trusted senders
· Brick 25 (cluster trade) → child inherits parent's cluster-level
  reputation (if parent's trust was for cluster_0, child trusts cluster_0)
· Brick 29 (evolution) → selection can favor spores with higher
  trust values for useful senders.  Reputation evolution — future brick

Experiments

1. demo() — two panels:
   · Left: bar chart of parent's trust_scores vs child's inherited
     trust_scores.  Identical bars — inheritance is exact
   · Right: effective signal sensed by inherited child vs naive child.
     0.45 vs 0.25 — the difference in behavior
2. Multi-generation trust chain: parent (trust 0.9) → spore →
   child (inherits 0.9) → child sporulates → grandchild (inherits 0.9).
   Trust preserved across generations.  The reputation is heritable
   indefinitely (until decay)
3. Trust decay across generations: parent trust 0.9 → 100 steps →
   germinate → child starts with 0.9 (dormancy doesn't decay trust).
   Child then runs 100 steps → trust decays to ~0.45.  Dormancy is
   frozen time; active life is decaying time.
4. Selection for trust (future brick): evolve a population where
   spores carry trust in a "reliable" sender vs an "unreliable" sender.
   Fitness = child's effective signal + trade value.  Selection should
   favor spores that trust reliable senders.  Trust evolution.
5. Inherited trust + pricing: child with inherited trust 0.9 pays
   rate 1.1.  Child with naive trust 0.5 pays rate 1.5.  The child
   trades with parent's reputation.  Combine with Brick 25's
   ClusterAwareTradingEndpoint for full economic demo.
6. Trust + cluster trade: parent's trust is for cluster_0 (Brick 24
   attribution).  Child inherits trust for cluster_0.  When cluster_0
   signals, child responds at parent's trust level.  Cluster
   reputation travels across generations.
7. Dormancy + trust: spore sits dormant for 1000 steps.  Trust
   unchanged (0.9).  Germinate → child has trust 0.9.  Long-term
   dormancy is the safest way to preserve reputation — no decay
   during dormancy.
8. Reputation inheritance in trade networks: build a scenario where
   parent colony trades with partners A, B, C at rates 1.1, 1.3, 1.5
   (trust 0.9, 0.7, 0.5).  Sporulate.  Germinate child in new ecosystem
   that also has A, B, C as trading partners.  Child immediately
   trades at parent's rates — no learning period needed.
9. Cross-species reputation: parent tomato trusts a bean sender.
   Spore from parent inherits trust in that bean.  Child tomato (or
   other species) germinated from spore inherits the trust.  Trust
   is cross-species persistent.  Species affects sensitivity, not
   trust — trust is per (sender, channel) regardless of species.
10. Evolution of trust (future brick): population of spores with
    varying trust in a "decoy" sender (one that emits unreliable
    signals).  Fitness = child's effective response to real signals
    minus effective response to decoy.  Selection should lower
    trust in the decoy.  Trust values become subject to selection.
