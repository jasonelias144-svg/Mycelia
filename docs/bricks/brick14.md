# Brick 14: Endpoint Agent

**Wraps:** nothing — *attaches to* Bricks 1–13 as a substrate
**Wrapped by:** Brick 15 (Signal Field) will add cross-node propagation
**File:** `brick14_endpoint_agent.py`
**Status:** ✅ 17 tests passing

### Purpose

The conceptual shift: **the mycelium becomes the medium, the
endpoint becomes the agent**.  Brick 14 introduces the *principal*
of the protocol cycle — a plant-like entity that attaches to the
substrate at one or more root interfaces, maintains internal state
(carbon, nitrogen, defense readiness), and can emit / sense / receive
signals through the substrate.

Brick 14 delivers:
- **SignalRegisters** — a side table of per-agent signal concentrations
  (no substrate modification; local to each agent)
- **Species** — profiles with per-channel sensitivity and emission cost
- **PlantEndpoint** — the principal, with internal state and costly
  emission / semantic interpretation on receive

**Scope boundary (deliberate)**: signals emitted at a root live only
at that root.  Cross-node propagation is Brick 15's job.  Endpoints
*sharing a root* can communicate; endpoints at *different roots* cannot
— yet.

### Theoretical basis

Common mycorrhizal networks connect *plants*, not hyphae.  The plant
is the principal; the fungus is the conduit.  This brick models the
principals.  The "medium is semantically neutral" principle comes from
the biology: an emitted chemical signal is just a concentration.  Its
*meaning* — defense, alarm, quorum — is entirely receiver-side,
decoded by species-specific receptors.

### Interface

```python
class SignalRegisters:
    def __init__(self, decay_rate=0.0)
    .get(agent_id, channel) -> float
    .add(agent_id, channel, delta) -> None
    .set(agent_id, channel, value) -> None
    .channels_at(agent_id) -> dict
    .total_concentration() -> float
    .step(dt=1.0) -> None

@dataclass
class Species:
    .name: str
    .defense_sensitivity: dict[channel -> float]
    .emission_cost: dict[channel -> float]
    .preferred_trade: tuple[str, str]
    .defense_threshold: float
    .defense_decay: float

SPECIES_LIBRARY = {"tomato": Species, "bean": ..., "fern": ..., "pine": ...}

class PlantEndpoint:
    def __init__(endpoint_id, root_interfaces, species,
                 carbon_reserve=10.0, nitrogen_reserve=5.0,
                 defense_readiness=0.0)
    .attach(substrate) -> self       # validation only
    .is_attached(substrate=None) -> bool
    .emit(registers, channel, amount) -> bool   # costly
    .sense(registers, channel) -> float          # raw read
    .receive(registers, channel) -> float        # read + respond
    .step(dt=1.0) -> None                        # decay
    # history:
    .emitted_history, .sensed_history, .received_history
```

Design decisions

Decision Rationale
Signals as a side table, not on agents Keeps Bricks 1–13 untouched. Brick 10 uses the same pattern for conductance
emit returns bool "Unaffordable" is a meaningful outcome — silent failure hides it. Caller must check
Cost deducted at emission Costly signaling is the substrate for Brick 16's trust model. Costly-by-design, not a bug
per_root = amount / len(roots) Signal is split across root interfaces. A multi-root plant spreads its signal; the receiver's sense averages across its roots
sense returns mean × sensitivity Raw read is averaged over roots, then interpreted by species sensitivity. Semantic neutrality preserved: the medium didn't change the value; species did
receive = sense + respond Separate from sense because polling vs reacting are distinct. A defensive state change is different from an observation
receive threshold is species-specific A tomato responds to 0.4 herbivory signal; a fern requires 0.5. Different species, different thresholds — as in biology
defense_readiness capped at 1.0 Bounded state; can't pump infinitely with repeated signals
defense_decay per step Defense readiness is an active, transient state. Decays back to zero — matches plant immune dynamics
SignalRegisters.decay_rate separate from endpoint decay Signals fade at their own rate (channel-dependent in real systems; uniform here as a first pass). Endpoint state fades at species rate
attach validates only Doesn't modify substrate. No agent attributes patched. Purely additive layer
Root interface is a live agent ID Substrate contract: agents list with .agent_id. Works with Mycelium, MyceliumForager, PruningMyceliumForager — any variant

Validation

Test Proves
test_endpoint_attaches Valid roots → attach succeeds; is_attached True
test_attach_missing_roots Non-live roots → ValueError
test_empty_roots_rejected Empty roots at construction → ValueError
test_invalid_species_rejected Unknown species string → ValueError
test_local_emit_and_sense Single endpoint: emit → sense reads back the value
test_two_endpoints_sharing_root_communicate Two endpoints at same root see each other
test_different_roots_do_not_communicate Boundary test: cross-root comm is Brick 15's job; currently 0.0
test_species_specific_response Tomato (sensitivity 1.0) vs fern (0.2): same 0.5 signal → 0.5 vs 0.1
test_costly_emit Emission deducts amount × cost_per_unit from carbon_reserve
test_cannot_afford Unaffordable emission → False, no state change, no register write
test_defense_readiness_increases receive above threshold raises readiness (sensed × 0.5), capped at 1.0
test_below_threshold_no_response Below threshold → readiness unchanged
test_sense_averages_across_roots Multi-root endpoint: mean across roots = (0.6 + 0.3 + 0)/3 = 0.3
test_signal_decay SignalRegisters.step decays concentrations
test_defense_decay Endpoint.step decays readiness at species rate
test_substrate_unchanged Architecture invariant: mycelium.agents and mycelium.tree unchanged after attach+emit
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· The medium is semantically neutral. Same emitted value 0.5 →
  sensed 0.5 for tomato, sensed 0.1 for fern.  The signal is
  unchanged; the meaning differs.  No brick in 1–13 reads "herbivory."
· Signals are costly. Emission drains carbon.  A species with
  high cost per unit (pine) emits less for the same budget — Ents
  speak slowly and rarely.
· The substrate is unchanged. Attaching endpoints and emitting
  signals does not modify a single attribute of Bricks 1–13.  The
  protocol layer is strictly additive.
· The scope boundary is explicit. Different-root endpoints can
  not see each other in Brick 14.  This is the exact gap Brick 15
  fills.

Composition hooks

Downstream: Brick 15 (Signal Field) will add cross-node
propagation.  The mechanism is straightforward: SignalRegisters
becomes a field, and the transport layer (Bricks 5/10/11/12) gets
extended to diffuse signal between adjacent registers.  Endpoints
don't change; they still emit and sense.  Only the boundary
case (different_roots_do_not_communicate) flips from 0.0 to nonzero.

Upstream: PlantEndpoint consumes registers.get(r, channel) —
the substrate is never queried during emit/sense.  Brick 14 is
orthogonal to the substrate: you could substitute any transport
network that provides live agent IDs.

Deliberate non-interactions:

· Brick 8 (agent damage) removes agents — an endpoint whose only
  root dies becomes disconnected.  is_attached returns False.
  This is handled cleanly without new code.
· Brick 9 (learning) changes directional bias and priming — orthogonal
  to endpoint state.  No interaction yet; potential future coupling
  (does a learning colony route defense signals better?).

Experiments

1. demo() — 4 endpoints, 1 emitter, 3 receivers.
   · tomato_a emits herbivory (0.8, cost 0.24 from carbon_reserve)
   · tomato_b (shared root): senses 0.8 → defense 0.40
   · fern_c (shared root): senses 0.16 (sensitivity 0.2) → defense 0.00
   · pine_d (different root): senses 0.00 → defense 0.00
   The demo plot shows the boundary clearly: shared-root group
   reacts, distant endpoint doesn't yet.
2. Set carbon_reserve=0.1 on tomato_a.  Its emit fails.
   Nothing arrives.  Enforces the "costly signaling" principle.
3. Give pine a large emission — pine.emit(registers, "herbivory", 5.0)
   costs 5.0 × 0.5 = 2.5 carbon.  Compare with tomato 5.0 × 0.3 =
   1.5.  Same signal, more cost.  Pine is the Ent.
4. Add a tomato with 3 roots — emission splits 0.8/3 each.
   Compare with a tomato with 1 root getting full 0.8.  Multi-root
   plants broadcast diluted.  Biological analog: a large plant's
   signal spreads across its whole root system.
5. Chain of endpoints sharing roots pairwise — ep1 at root A,
   ep2 at roots A and B, ep3 at root B.  Ep1 emits → ep2 senses
   → ep2 forwards by re-emitting → ep3 senses.  This works in Brick
   14 (it's a multi-hop relay implemented by endpoints, not by
   the substrate).  Brick 15 will make this automatic via signal
   field propagation; in Brick 14 it's manual but functional.  This
   is a useful demonstration that endpoint-level relay is possible
   even without a signal field — the substrate is just the
   register storage, not the routing.
6. Watch defense decay — after an emission, call endpoint.step()
   20 times.  Readiness decays by 0.01 per step.  Over 100 steps,
   readiness returns to zero.  Signals have half-lives; immune
   responses wind down.  Both are realistic.
