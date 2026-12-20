# Brick 11: Anastomosis

**Wraps:** Brick 10 (AdaptiveTransportLayer) — subclasses it
**Wrapped by:** nothing directly (Brick 7's façade can use it via
`AnastomosisMyceliumForager`)
**File:** `brick11_anastomosis.py`
**Status:** ✅ 12 tests passing

### Purpose

Convert the transport graph from a **tree** into a **graph** by
allowing spatially-close agents to form **cross-edges**. This is
the structure Fricker et al. describe in §4.2: "tangential hyphal
fusions or anastomoses occur as the colony develops to form an
interconnected mycelial network."

The tree (`mycelium.tree`) stays intact — parent-child relations
still drive memory inheritance (Brick 3) and momentum inflow
(Brick 6). Cross-edges live alongside conductance on the transport
layer.

### Theoretical basis

**Fricker et al. §4.2 p2** — anastomosis is the mechanism that
turns a tree into a graph.

**Fricker et al. §4.2 p4** — "the alpha coefficient ... gives the
number of closed loops or cycles present as a fraction of the
maximum possible for a planar network with the same number of
nodes." Observed values: ~0.11 for control systems, ~0.20 for
systems with an additional resource.

**Fricker et al. §4.3 p5** — "several cords competing before one
thickens up sufficiently to achieve dominance." **This observation
requires parallel paths** — the tree topology of Brick 10 had none.
Brick 11 provides them.

**Fricker et al. §4.6 p11** — "the same structures that confer
good transport efficiency also show good resilience, with the
persistence of a centrally connected core." Loops are the resilience
mechanism.

### Interface

```python
class AnastomosisTransportLayer(AdaptiveTransportLayer):
    # inherits: agents, tree, dead_agents, branch_events, step_count,
    #           total_born, population_history, step, _transport_energy,
    #           _signal_stress, edge_conductance, total_conductance
    .anastomosis_radius      # float
    .form_anastomosis_every  # int
    .cross_edges             # set[frozenset({u, v})]
    ._form_anastomoses()     # called every `form_anastomosis_every` steps
    ._edges()                # overridden: yields tree + cross edges
    ._agent_conductances()   # mean incident conductance per agent
    .alpha_coefficient()     # loops / max_planar_loops

class AnastomosisMyceliumForager(MyceliumForager):
    # inherits: step, positions, population, apply_damage
    def __init__(self, field, *, anastomosis_radius=12.0,
                 adaptive_kwargs=None, **kwargs)
