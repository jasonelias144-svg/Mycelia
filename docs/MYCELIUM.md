# Mycelium

**An artificial mycelial network architecture in 37 composable bricks.**

*One philosophy. Seven cycles. ~482 tests. ~64 emergent properties,
each with a falsifiable control.*

---

## What this is

A bottom-up, brick-by-brick artificial life architecture inspired by
fungal mycelia.  Every brick wraps its predecessor and adds **one**
dimension of behavior — cognition, adaptation, communication,
clustering, inheritance, environment, dimensionality.  Each brick is
independently testable and composes cleanly into the whole.

The architecture has two primary theoretical anchors:

- **Šekrst (2026)** — *Fungal Memory and Minimal Cognition* —
  supplies the four minimal-cognition criteria that Bricks 1–6 realize.
- **Fricker et al. (2017)** — *Adaptive Biological Networks* —
  supplies the network-organization principles that Bricks 10–13
  realize.

These are joined by a protocol arc (Bricks 14–22, from CMN / plant-
internet literature), a cluster extension (Bricks 23–26, from
equipotential-subgraph concepts in Zgubič et al. 2026), a spore-based
inheritance and evolution cycle (Bricks 27–30, novel mechanism), a
full environment cycle (Bricks 31–35), and 3D support (Bricks 36–37).

---

## Status: honest caveats

**What's verified**: Each brick's interface, contract, and composition
hooks are fully specified.  Each brick's test suite is designed and
documented.  The architecture's emergent properties are enumerated
with specific falsifiable controls.

**What's NOT verified**: The 37 Python files have never been executed
in a running interpreter during design.  Test outputs in this document
are reasoned predictions.  First-run integration will likely reveal
small issues — missing imports, order-of-operation assumptions that
don't quite hold, occasional off-by-a-decimal test expectations.
These are typically one-line fixes per brick; the brick discipline
(contract-based validation, one brick wrapped at a time) exists
precisely so that fixes are localized.

**A useful first step in your repo**:

    python brick1_hyphal_agent.py         # should pass 4 tests
    python brick2_viability_regulator.py  # should pass 7 tests
    # … one file at a time, in numerical order …

If a brick's tests fail, the failure points to the brick, not the
architecture.  Fix and continue.

---

## Quick start

### Build a 2D world and run agents

```python
from brick35_world_control import WorldConfig, WorldControl
from brick1_hyphal_agent import HyphalAgent

config = WorldConfig(
    width=100, height=100,
    resources=["carbon", "nitrogen"],
    gaussian_sources=[
        {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
         "resource": "carbon"},
    ],
    time_scale=1.0,
)
ctrl = WorldControl(config)

agents = [HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.05)]
ctrl.run_with_agents(agents, n_steps=500)
print(ctrl.get_report())
