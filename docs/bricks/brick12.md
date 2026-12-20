# Brick 12: Pruning + Recycling

**Wraps:** Brick 11 (AnastomosisTransportLayer) — subclasses it
**Wrapped by:** nothing directly (Brick 7's façade can use it via
`PruningMyceliumForager`)
**File:** `brick12_pruning_recycling.py`
**Status:** ✅ 13 tests passing

### Purpose

Close the other half of the anastomosis story. Brick 11 adds loops;
Brick 12 removes the ones that don't pay. Fricker et al. §4.2 p4:

> "selective loss of connections and thinning out of the fine mycelium
> and weaker cords ... recycling of the intervening redundant material
> to support further extension"

Two mechanisms:
1. **Prune cross-edges** whose low-flux streak exceeds `prune_patience`.
2. **Recycle the pruned material** — to incident agents' energy
   (default, paper-faithful), or to surviving edges (optional).

**Tree edges are never pruned.** The skeleton stays. Only redundant
cross-edges (the "fine mycelium and weaker cords") get cut.

### Theoretical basis

**Fricker et al. §4.2 p4** — the alpha transient. The paper observed
alpha rising from 0 (tree phase) to ~0.20 as anastomoses formed, then
plateauing or slightly falling as redundant loops were pruned. The
transient is a signature of *self-organized minimalization* — the
colony builds more than it needs, then thins out.

**Fricker et al. §4.7 p12** — the Physarum model is exactly this
loop: "reinforcement of tubes with high flux, and decay of tubes with
low flux." Brick 10 gave the reinforcement; Brick 12 gives the
material recovery that makes it adaptive across timescales.

### Interface

```python
class PruningTransportLayer(AnastomosisTransportLayer):
    # inherits: agents, tree, cross_edges, conductance, alpha_coefficient,
    #           edge_conductance, total_conductance, step, _edges,
    #           _form_anastomoses, _transport_energy, _update_conductances
    .prune_patience          # int; steps of low flux before pruning
    .recycle_to_energy       # bool
    .recycle_to_edges        # bool
    .prune_events            # list[(step, frozenset_edge, conductance)]
    .total_recycled          # float
    .alpha_history           # list[(step, alpha)]
    ._prune_edges()          # called after super().step()
    ._recycle(key, w)        # recycle one pruned edge
    .pruning_stats()         # dict summary

class PruningMyceliumForager(MyceliumForager):
    def __init__(self, field, *, transport_kwargs=None, **kwargs)
