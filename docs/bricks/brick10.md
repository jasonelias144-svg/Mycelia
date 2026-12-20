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
