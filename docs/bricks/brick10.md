# Brick 10: Adaptive Transport

**Wraps:** Brick 5 (TransportLayer) — subclasses it
**Wrapped by:** nothing directly (Brick 7's façade can use it via
`AdaptiveMyceliumForager`)
**File:** `brick10_adaptive_transport.py`
**Status:** ✅ 9 tests passing

### Purpose

Give each parent-child edge a **conductance** `w_e` that evolves based
on the flux the edge has carried. High-flux edges thicken; idle edges
atrophy. This is the Physarum model (§4.7) ported to our tree.

The mechanics are the paper's: `flux = w_e · diffusion_rate · (E_u − E_v)`.
After each transport step, `w_e` is updated by reinforcement (`+α·|flux|`)
or decay (`−β`), clipped to `[min, max]`.

### Theoretical basis

**Fricker et al. (2017) §4.3** — "the ability of fungal networks to modify
link strengths in a dynamic way is crucial to achieve high transport
capacity." The paper's measurement: differential weighting gives >4×
local efficiency vs uniform weighting at the same cost (Fig 4.3, p7).
That's the target: **Brick 10 should improve transport efficiency
through adaptation**, without changing topology.

**Fricker et al. (2017) §4.7** — the explicit Physarum model:
"non-linear positive reinforcement of tubes with high flux, and decay
of tubes with low flux." Brick 10 implements exactly this.

**The paper's winner-take-all observation (§4.3 p5)** — "several cords
competing before one thickens up sufficiently to achieve dominance" —
requires parallel paths. A tree cannot provide them. **This brick
delivers the mechanism's building blocks; Brick 11 (Anastomosis) will
deliver the parallel paths.**

### Interface

```python
class AdaptiveTransportLayer(TransportLayer):
    # inherits: agents, tree, dead_agents, branch_events, step_count,
    #           total_born, population_history, step, _edges, _live_map
    .edge_conductance(p, c) -> float    # read-only; no auto-init
    .total_conductance() -> float
    .conductance -> dict[frozenset -> float]

class AdaptiveMyceliumForager(MyceliumForager):
    # inherits: step, positions, population, apply_damage
    # swap: .transport is AdaptiveTransportLayer
    #       .stepper is SpitzenkoerperEmulator(adaptive_transport)
    def __init__(self, field, *, transport_kwargs=None, **kwargs)
```

Design decisions

Decision Rationale
Subclass TransportLayer, don't wrap Preserves Brick 6's _compute_net_inflow hook and all downstream compatibility. Brick 6's inflow estimate is approximate (uses uniform diffusion_rate, ignores w_e) but directionally correct
edge_conductance is read-only (no auto-init) Decouples "reading a value for flux computation" from "creating a state entry." Fresh-edge detection happens in _update_conductances via key not in self.conductance
Grace period for fresh edges New edges get initialized to initial_conductance on their first step; only decay on step 2+. Prevents immediate pruning of newly-branched edges
Reinforce before apply Conductance update uses fluxes computed from current state. Conductance state at end of step = f(flux that just happened). Correct positive feedback
_compute_net_inflow in Brick 6 unchanged The momentum boost from Brick 6 is directionally correct even when w_e ≠ 1. Since the boost is capped at min(1, inflow/normalization), factor-of-w_e error rarely matters
Auto-cleanup of dead edges After each _update_conductances, keys where any endpoint is dead are removed. Keeps dict bounded
AdaptiveMyceliumForager subclasses MyceliumForager Doesn't touch Brick 7. Users get the same four-method interface as before
transport_kwargs separated The adaptive parameters don't collide with MyceliumForager's kwargs, and callers pass them as one dict

Validation

Test Proves
test_reinforcement_high_flux High-flux edge grows: 1.0 → 1.08 in one step (matches analytical formula 1 + 0.5·0.16)
test_decay_low_flux Idle edge decays only after grace step: 1.000 then 0.950
test_conductance_bounds Stays in [0.2, 2.0] across 50 aggressive steps
test_conductance_divergence Two edges with different gradients diverge 20× over 50 steps (w_A=2.16, w_B=0.10)
test_efficiency_improvement Adaptive network moves 3.7× more flux than uniform across 20 steps
test_conductance_cleanup Dead edges removed from conductance dict
test_interface_compatible isinstance(tr, TransportLayer) and all expected attrs present
test_full_stack_compatible AdaptiveMyceliumForager still chemotaxes (x=78.6 from x=20)
test_determinism Same seed → identical conductance trajectory

Key architectural properties guaranteed by the tests:

· Positive feedback is real and analytical. test_reinforcement_high_flux
  checks the exact numerical value (1.08) implied by the formula — not
  just "it went up."
· Divergence emerges from gradient difference alone. No special
  rule codes divergence; two edges starting equal simply respond to
  their local fluxes, and the higher-flux one wins.
· Efficiency is quantifiable. 3.7× flux improvement in 20 steps,
  matching the paper's >4× local efficiency claim qualitatively.

Why winner-take-all is NOT claimed here: A tree has no parallel
paths. Brick 10 can make edges from the same root diverge, but that is
not the paper's "competing cords" phenomenon. That requires loops.
Brick 11 will deliver them.

Composition hooks

Downstream: no brick directly wraps Brick 10 — it's a substitution for
Brick 5. But AdaptiveMyceliumForager is a drop-in for MyceliumForager,
so Bricks 8 (damage), 9 (learning), and future bricks all use it
transparently.

Upstream: Brick 11 (Anastomosis) will replace _edges() with a general
graph, at which point Brick 10's conductance mechanism finally has
parallel paths to diverge between.

Experiments

1. demo() — two colonies, same field, same seed. Left: uniform
   (Brick 5). Right: adaptive (Brick 10). Line thickness shows edge
   conductance. Bottom panel: total conductance over time (adaptive grows,
   uniform is flat).
2. Increase reinforce_rate to 2.0 — very fast learning, brittle.
   Edges lock in early. Compare with reinforce_rate=0.1 — slow,
   adaptive, but the network barely reweights.
3. Set decay_rate=0.0 — no atrophy. Conductances only grow.
   Eventually everything hits conductance_max. Equivalent to a
   "one-way learning" baseline.
4. Set flux_threshold=1.0 — nothing reinforces because flux is
   always < 1.0. Everything decays. Isolates the threshold's role.
5. Cross with Brick 8 — run AdaptiveMyceliumForager in the
   clustered-damage experiment. Question: does the adaptive network
   reroute around damage via high-conductance paths, or does it just
   redistribute flow equally? Track total_conductance before and
   after damage.
6. Cross with Brick 9 — persistent learning with adaptive transport.
   Does network-scale memory plus conductance learning compound?
   Hypothesis: yes, on the moving-source benchmark, the combination
   should beat either alone.
