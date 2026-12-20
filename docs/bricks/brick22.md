# Brick 22: Damage + Quorum

**Wraps:** Brick 13 (EdgeDamageExperiment) applied to Bricks 14–21
**Wrapped by:** nothing — closes the extension cycle
**File:** `brick22_damage_quorum.py`
**Status:** ✅ 11 tests passing

### Purpose

The culminating cross-brick test: **does substrate damage break
collective defense?**

Two clusters on the substrate — tomatoes (fast quorum, threshold 2)
and pines (slow quorum, threshold 5) — separated by a bridge edge.
Signal from a tomato triggers the tomato quorum, which emits a cascade
that propagates to the pines and lowers their quorum threshold.

Three regimes tested:

- **Intact bridge**: cascade reaches pines → pines fire.
- **Broken bridge** (via Brick 13 `break_edge`): cascade blocked → pines never fire.
- **Broken bridge + cross-edge loop** (Brick 11): cascade reroutes → pines fire.

The mechanism demonstrates the **entire protocol stack is downstream
of the substrate**:

    Brick 13 edge damage
    → Brick 15 signal field loses propagation paths
    → Brick 21 cascade cannot reach far cluster
    → Brick 18 collective response for that species fails

### Theoretical basis

**Culminating cross-brick emergence.** Every prior brick's claim is
load-bearing here:

- **Brick 13** damages edges (not agents) — long-thin first (the paper's model)
- **Brick 11** provides loops — the structural redundancy that restores resilience
- **Brick 15** propagates signal along surviving edges
- **Brick 18** fires quorums per species
- **Brick 21** cascades across species via threshold reduction

**The paper's central resilience thesis** (Fricker et al. §4.6) was
established at the substrate layer (Brick 13).  Brick 22 extends it to
the protocol layer: **a mycelium that can regrow from damage also
preserves the collective defenses of the plants connected through it.**

This is the "damage matters" result the paper argued for — a real
mycelium's resilience isn't just about hyphal survival, it's about
preserving the collective communication it carries.  Break the colony,
break the forest's alarm system.

### Interface

```python
# New helpers in brick22
class _ClusterForager:
    """Minimal wrapper with .mycelium + .transport."""
    def __init__(mycelium, transport)

def _build_cluster_substrate(n_tomato=3, n_pine=4,
                              has_bridge=True, has_loop=False)
    # returns (forager, mycelium)

def _setup_cluster_scenario(n_tomato=3, n_pine=4,
                              has_bridge=True, has_loop=False,
                              diffusion_rate=0.5)
    # returns (forager, field, tomatoes, pines, all_endpoints)

def _run_scenario(n_tomato=3, n_pine=4, has_bridge=True,
                   has_loop=False, break_bridge=False,
                   n_steps=30, signal_threshold=0.01)
    # wraps setup + optional Brick 13 break_edge + Brick 21 runner
    # returns same shape as Brick 21's result
