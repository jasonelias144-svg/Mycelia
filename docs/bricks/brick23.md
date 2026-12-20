# Brick 23: Equipotential Substrate Clusters

**Wraps:** any forager variant (Bricks 7, 10, 11, 12) — pure wrapper
**Wrapped by:** nothing yet
**File:** `brick23_equipotential_clusters.py`
**Status:** ✅ 15 tests passing

### Purpose

Add **functional clusters** to the substrate.  Strongly-coupled agents
(connected by edges whose conductance exceeds a threshold) share
certain state variables exactly — energy, directional bias, stress
priming.  This introduces "cluster" as a new organizational level
between individual agent and colony.

**Inspired by** the "equipotential subgraph" concept from CANOS-Switch
(Zgubič et al., 2026).  In power grids, closed switches create
equipotential subgraphs — connected bus sets that must share voltage
and share power balance.  The constraint *emerges from the topology*,
not from a learned decision.  The analog in our substrate: an edge
whose conductance is high enough that treating its endpoints as
separate units becomes misleading.

**Additive only** — no existing brick is modified.  `EquipotentialSubstrate`
is a wrapper around any forager with `.mycelium.agents` and
`.transport._edges()` / `.edge_conductance()`.

### What's NOT here (and why the brick is honest)

The CANOS-Switch paper's *primary* contribution is a **learned discrete
topology optimization framework**: a two-stage GNN that decides which
switches to open/close to minimize thermal overload, trained
unsupervised with a loss composed of thermal + voltage-violation +
power-balance terms, with straight-through estimators for gradient
flow through discrete decisions.

That framework does *not* map onto our substrate:

- **No global objective** — Bricks 1–13 are emergent-dynamics bricks;
  the substrate doesn't *optimize* anything
- **Rule-based topology decisions** — branching (Brick 4) and pruning
  (Brick 12) fire from local rules, not from a trained policy
- **Already-differentiable transport** — Brick 5/10's energy flow is a
  linear function of conductance and energy gap; the machinery that
  makes CANOS-Switch's topology differentiability hard doesn't exist
  in our substrate because our topology changes are local

Those would be *future* bricks (a "learned topology policy" subsystem
of 3–4 bricks: policy interface, objective, differentiable relaxation,
training loop).  Brick 23 is the *smallest* genuine connection: one
concept (equipotential subgraphs), applied as a *constraint*, not as
learned optimization.

### Interface

```python
class EquipotentialSubstrate:
    def __init__(self, forager, conductance_threshold=3.0, sync_every=1)
    # new methods:
    .find_clusters() -> dict[root_id -> list[agent_id]]
        # union-find over strong edges (conductance > threshold);
        # returns only components of size >= 2
    .sync_pass() -> list[record]
        # averages energy, bias, priming across each cluster
    # step:
    .step(field, dt=1.0) -> None
        # runs forager.step(), increments step_count,
        # runs sync_pass() if step_count % sync_every == 0
    # state:
    .step_count, .sync_count, .cluster_history, .sync_log
    # pass-throughs:
    .agents, .population, .positions()
