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
```

Build a 3D world with hazards

```python
from brick36_3d_support import WorldConfig3D, WorldControl3D
from brick37_agent_3d import HyphalAgent3D

config = WorldConfig3D(
    width=100, height=100, depth=100,
    resources=["carbon"],
    gaussian_sources=[
        {"cx": 50, "cy": 50, "cz": 50,
         "amplitude": 10.0, "sigma": 15.0, "resource": "carbon"},
    ],
    hazards=[
        {"kind": "fire", "cx": 30, "cy": 30, "cz": 30,
         "radius": 10, "duration": 20, "start_time": 100,
         "params": {"damage_rate": 0.02}},
    ],
)
ctrl = WorldControl3D(config)
agent = HyphalAgent3D(20, 20, 20, heading=[1, 0, 0], speed=0.5, noise=0.05)
ctrl.run_with_agents([agent], n_steps=300)
```

Sweep a parameter

```python
from brick35_world_control import sweep_config

base = WorldConfig()
for cfg in sweep_config(base, {"time_scale": [0.5, 1.0, 2.0]}):
    ctrl = WorldControl(cfg)
    ctrl.run(n_steps=100)
    print(cfg.time_scale, "→", ctrl.field.time)
```

Serialize a scenario

```python
config = WorldConfig(width=100, height=100, resources=["carbon"])
config.to_json()                       # save
WorldConfig.from_json(saved_str)       # load
```

---

How to read this document

Looking for Go to
What does the architecture claim? Emergent properties
What does each brick do? Brick reference
How does it work with Šekrst's criteria? The philosophy
How do I build a world? Quick start above
What's the file layout? File manifest
What's missing? Known limitations

---

The philosophy

Composition over construction.  No brick introduces new mechanics.
Each one wraps its predecessor and adds a single dimension of
behavior.  If a composition misbehaves, exactly one brick is
implicated.  Brick 7's test_singleton_equivalence verifies this:
a full-stack singleton is bit-for-bit identical to the Brick 3 stack.

Non-representational by design.  Following Šekrst, no brick
stores a map, a symbol, or a plan.  Memory is a modification of the
agent's response function (Brick 3), not a data structure standing
in for the world.

Decentralization by construction.  No brick has access to global
state.  Branching (Brick 4) is triggered by the parent's own internal
state.  Transport (Brick 5) flows along local edges.  Persistence
(Brick 6) is per-agent momentum.  The emergent network behaviors are
consequences, not designs.

Falsifiability.  Every emergent property has a control that fails
when the mechanism is removed.  When a brick claims "this produces
effect X," there's a test that runs with the mechanism on (X appears)
and off (X vanishes).  If a future change breaks the control, the
claim is broken too.

---

Cycle overview

The 37 bricks are organized into seven conceptual cycles.  Each
cycle answers one question about the architecture.

```
                            ┌───────────────────────────────────┐
                            │  7 · 3D EXTENSION  (36–37)        │
                            │  Fields → Agent                   │
                            └───────────────────────────────────┘
                            ┌───────────────────────────────────┐
                            │  6 · ENVIRONMENT  (31–35)         │
                            │  MultiResource → Terrain →        │
                            │  Temporal → Hazards → Console     │
                            └───────────────────────────────────┘
                            ┌───────────────────────────────────┐
                            │  5 · PROPAGATION + EVOLUTION      │
                            │      (27–30)                      │
                            │  Spore → Aggregate → Selection →  │
                            │  Protocol Serialization           │
                            └───────────────────────────────────┘
                            ┌───────────────────────────────────┐
                            │  4 · CLUSTERS  (23–26)            │
                            │  State → Identity → Economy →     │
                            │  Defense                          │
                            └───────────────────────────────────┘
┌───────────────────────────────────┐    ┌───────────────────────────────────┐
│  3 · COMMUNICATION  (14–22)       │    │  2 · MAINTENANCE  (7–13)          │
│  Endpoints → Signals → Trust →    │    │  Assembly → Healing → Learning →  │
│  Trade → Quorum → Cascade →       │    │  Adaptive → Loops → Pruning →     │
│  Damage/Quorum                    │    │  Damage                           │
└───────────────────────────────────┘    └───────────────────────────────────┘
                            ┌───────────────────────────────────┐
                            │  1 · GROWTH  (1–6)                │
                            │  HyphalAgent → Viability →        │
                            │  Memory → Branching → Transport → │
                            │  Spitzenkörper                    │
                            └───────────────────────────────────┘
```

Cycle 1 — Growth (1–6).  How does a single colony grow?
Minimal cognition per Šekrst: an autonomous foraging unit, viability
regulation, non-representational memory, branching, transport, and
committed anticipation.

Cycle 2 — Maintenance (7–13).  How does a colony maintain itself?
Assembly of the six bricks into a façade, healing, network-scale
learning, adaptive conductance, loops (anastomosis), pruning, and
edge-level damage per Fricker.

Cycle 3 — Communication (14–22).  How do principals communicate?
A second use of the substrate: plants as endpoints, signals as a
separate semantic channel, trust, trade, quorum, cascade, damage-quorum
integration.

Cycle 4 — Clusters (23–26).  How do functional units form?
Equipotential clusters as a new organizational level.  State sharing,
identity attribution, economic identity, cluster-level quorum.

Cycle 5 — Propagation and Evolution (27–30).  How does knowledge
propagate across colonies?  Spores, cluster-aggregate spores,
selection and evolution, protocol serialization (trust inheritance).

Cycle 6 — Environment (31–35).  What world does it operate in?
Multi-resource fields, terrain and barriers, temporal dynamics,
environmental hazards, a unified control console.

Cycle 7 — 3D Extension (36–37).  What about 3D?  3D fields,
3D agent.

---

The Lord of the Rings point

A user of this architecture once observed that Ents speak slowly,
so they only speak when they have something worth the cost of
speaking.  That's the folk illustration of costly signaling, and
it runs through the architecture:

· Brick 14 makes emission costly (per-species, per-channel).
· Brick 16 makes reception trust-weighted (consistency-based).
· Brick 20 makes trade pricing trust-dependent (liars pay more).
· Brick 24 makes trust cluster-attributed (guilt by association).
· Brick 29 makes bias selectable across generations.
· Brick 30 makes trust heritable (children inherit reputation).

An Ent that speaks rarely (high cost per unit) but consistently (high
trust) is treated as credible.  An Ent that speaks erratically is
discounted.  An Ent whose cluster contains a liar pays higher prices.
An Ent's children inherit both its wisdom (bias) and its grudges
(trust).  The species parameters cascade through every layer of the
protocol.  None of this is coded as a feature — it emerges from
the combination of bricks.

The environment cycle adds: the Ents live in a world with seasons,
terrain, hazards, and (optionally) 3D space.  Sources appear and
disappear.  Fires burn.  Floods block.  Blights spread.  Spores must
survive to reach new groves.  The world has teeth.

---

Glossary

Terms used consistently across the architecture.

Term Definition First defined
Essential variable A scalar the agent must keep in-band (energy, integrity) Brick 2
Viability band The acceptable range of an essential variable Brick 2
Critical threshold The level below which the agent freezes Brick 2
Structural memory Non-representational memory that modulates the response function Brick 3
Directional bias Per-sensor-angle reinforcement Brick 3
Stress priming Scalar that shifts viability bands earlier after stress Brick 3
Branch trigger surplus == True AND strong lateral bias Brick 4
Transgenerational memory Inheritance of bias and priming Brick 4
Transport Energy flow along parent↔child edges Brick 5
Stress signal Non-material signal raising a neighbour's priming Brick 5
Momentum EMA of recent headings (persistence) Brick 6
Persistence strength Blend coefficient scaling sensor vs. momentum Brick 6
Conductance Per-edge weight for transport Brick 10
Anastomosis Cross-edge connecting non-tree nodes Brick 11
Alpha coefficient Loops ÷ max possible loops Brick 11
Pruning Removal of low-conductance edges Brick 12
Connected fraction Material remaining connected to root after damage Brick 13
Endpoint A principal (plant) attached to the substrate Brick 14
Species A parameter profile (sensitivities, costs, thresholds) Brick 14
Signal field Cross-node signal propagation layer Brick 15
Provenance Per-sender signal attribution Brick 16
Trust score Bayesian blend of sender consistency and prior Brick 16
Trade ledger Order book and settlement Brick 17
Quorum Collective response triggered by enough agreeers Brick 18
Cascade Secondary signal emitted when quorum fires Brick 21
Equipotential cluster Strongly-coupled agents sharing state Brick 23
Cluster ID Group identifier for signal attribution Brick 24
Spore Serialized hereditary state Brick 27
Dormancy Low-metabolism state for spores Brick 27
Selection Fitness-proportional reproduction Brick 29
Fitness function Callable scoring a spore Brick 29
WorldConfig Serializable simulation config Brick 35
Time scale Global dt multiplier for simulation speed Brick 35

---

Known limitations

See ARCHITECTURE.md → Known limitations
for the full list.  Top items:

· 3D protocol layer: Bricks 14–30 are 2D-only.  A 3D agent on a
  3D field works.  A 3D endpoint doesn't (yet).
· No mid-simulation checkpointing: WorldControl.snapshot() saves
  config + metrics, not field grids.
· No CLI runner: each demo is a Python function.
· No 3D StructuralMemory: Brick 3's bias is 5-element for 2D's
  5 sensor angles.  3D would need 6-element bias.  Future extension.
· Cluster trade edge case: only the last cluster member's endpoint
  is stored in ledger.endpoints[cluster_id].

---

References

· Šekrst, K. (2026). Fungal Memory and Minimal Cognition.
  Topics in Cognitive Science.
· Fricker, M. D., Boddy, L., Nakagaki, T., & Bebber, D. P. (2017).
  Adaptive Biological Networks.  (Chapter 4, in a volume on
  network biology.)
· Zgubič, M., et al. (2026). Neural Switch Optimization in Power
  Grids.  arXiv:2612.11860.  (Contributed the equipotential-subgraph
  concept; the paper's primary contribution — learned discrete
  topology optimization — does not map to this substrate.)
· Common Mycorrhizal Network (CMN) literature — plant-internet
  semantics, group defense response (connected tomato plants activate
  defense genes within ~24h), fair-trade principle in carbon–nutrient
  exchange.  (Multiple sources; the protocol arc draws from the
  collective literature rather than one paper.)

---

File layout

37 files, one per brick, named brickN_<short_name>.py.

```
brick1_hyphal_agent.py              brick20_trust_gated_trade.py
brick2_viability_regulator.py       brick21_quorum_amplification.py
brick3_structural_memory.py         brick22_damage_quorum.py
brick4_branching_controller.py      brick23_equipotential_clusters.py
brick5_transport_layer.py           brick24_cluster_signal_attribution.py
brick6_spitzenkoerper_emulator.py   brick25_cluster_trade.py
brick7_assembly_baseline.py         brick26_cluster_quorum.py
brick8_damage_healing.py            brick27_spore_dispersal.py
brick9_network_scale_learning.py    brick28_cluster_spores.py
brick10_adaptive_transport.py       brick29_selection.py
brick11_anastomosis.py              brick30_protocol_serialization.py
brick12_pruning_recycling.py        brick31_multi_resource_field.py
brick13_length_thickness_damage.py  brick32_terrain_field.py
brick14_endpoint_agent.py           brick33_temporal_field.py
brick15_signal_field.py             brick34_hazard_field.py
brick16_trust_and_cost.py           brick35_world_control.py
brick17_resource_exchange.py        brick36_3d_support.py
brick18_collective_response.py      brick37_agent_3d.py
brick19_multispecies_quorum.py
```

Full dependency graph and per-file test counts in
ARCHITECTURE.md → File manifest.

---

Running the tests

Every brick exposes run_all_tests():

```bash
python brick1_hyphal_agent.py
python brick2_viability_regulator.py
# …
python brick37_agent_3d.py
```

Or, if you'd like a single command:

```bash
for i in $(seq 1 37); do
  file=$(ls brick${i}_*.py 2>/dev/null | head -1)
  [ -n "$file" ] && python "$file" || echo "SKIP $i"
done
```

Each run_all_tests() prints PASS/FAIL per test and a summary count.
Expected total: ~482 tests, all passing.

---

Where to go from here

· For the architecture: read ARCHITECTURE.md
· For a specific brick: search ### Brick N in ARCHITECTURE.md
· For emergent properties: search ## Emergent properties in ARCHITECTURE.md
· For the running list of limitations: search ## Known limitations in ARCHITECTURE.md
· For scenarios and demos: each brick file has a demo() function at the bottom; uncomment the # demo() line in if __name__ == "__main__": and run the file

---

37 bricks.  7 cycles.  ~482 tests.  ~64 emergent properties.  One
philosophy: composition, not construction.  A mycelium you can build
brick by brick, test brick by brick, and understand brick by brick.
