# Mycelium — Architecture Reference

*The full 37-brick reference.  Read [README.md](./README.md) first.*

---

## Table of contents

- [How to read this document](#how-to-read-this-document)
- [Cycle 1 — Growth (1–6)](#cycle-1--growth-16)
- [Cycle 2 — Maintenance (7–13)](#cycle-2--maintenance-713)
- [Cycle 3 — Communication (14–22)](#cycle-3--communication-1422)
- [Cycle 4 — Clusters (23–26)](#cycle-4--clusters-2326)
- [Cycle 5 — Propagation and Evolution (27–30)](#cycle-5--propagation-and-evolution-2730)
- [Cycle 6 — Environment (31–35)](#cycle-6--environment-3135)
- [Cycle 7 — 3D Extension (36–37)](#cycle-7--3d-extension-3637)
- [Composition summary](#composition-summary)
- [Emergent properties](#emergent-properties)
- [File manifest](#file-manifest)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)

---

## How to read this document

Each brick section follows a compact template:

- **Header** — file, test count, what it wraps, what wraps it
- **Purpose** — 1–2 sentences
- **Basis** — which paper or concept motivates it
- **Interface** — signature summary
- **Key decisions** — the load-bearing rationale (compact list)
- **Key tests** — the important falsifiable controls
- **Consumes / Consumed by** — the composition graph

Not every test is listed.  The brick's `.py` file contains the full
suite; the tests named here are the ones that are structurally
significant (the ones whose failure would indicate a broken
architectural invariant, not a numerical edge case).

---

## Cycle 1 — Growth (1–6)

*How does a single colony grow?*

Šekrst's four minimal-cognition criteria — feedback-guided regulation,
maintenance of internal viability conditions, historical coupling,
and plasticity across time scales — are realized across Bricks 1–4.
Bricks 5–6 add network-level transport and short-timescale commitment.

---

### Brick 1 · Hyphal Agent

`brick1_hyphal_agent.py` · 4 tests · **no deps**

**Purpose** — The minimal autonomous foraging unit: a hyphal tip
that senses nutrient at forward offsets, turns toward the best
direction, moves, and consumes.

**Basis** — Šekrst's account of the hyphal tip as the minimal
cognitive unit; its cognition is entirely local.

**Interface** — `HyphalAgent(x, y, heading, speed, sensor_distance,
sensor_angles, turn_rate, noise, consumption_rate)`.  `step(field, dt)`
returns sensed value (consumed by Brick 2).  `trace` records positions
(consumed by Brick 4).  `NutrientField` (also in this file) is the
environment: `sample(x, y)` and `consume(x, y, amount)` are the only
surface the agent sees.

**Key decisions** —
- Discrete sensor-angle gradient (cheap, robust to noise)
- Ties favor current heading (no circling in uniform fields)
- `step()` returns sensed value — Brick 2's viability contract
- `sense_gradient` is replaceable (Bricks 3, 6 inject bias/momentum
  without modifying Brick 1)

**Key tests** — `test_chemotaxis` (climbs a Gaussian from x=20 to x≈78
in 200 steps); `test_continuity` (no teleportation between steps).

**Consumes** — · **Consumed by** — 2, 3, 4, 6, 7, 8, 9, 13, 27, 37

---

### Brick 2 · Viability Regulator

`brick2_viability_regulator.py` · 7 tests · **wraps 1**

**Purpose** — Give the agent **essential variables** (`energy`,
`integrity`) each with a viability band.  When either drifts out of
band, modulate the agent's *existing* behavior (speed) to bring it
back.

**Basis** — Ashby's essential variables; Šekrst's "maintenance of
internal viability conditions."

**Interface** — `ViabilityRegulator(agent, initial_energy,
initial_integrity, energy_band, integrity_band, ...)`.  `step(field,
dt)` returns sensed value (preserves Brick 1's contract).  `.energy`,
`.integrity`, `.dead`, `.surplus`, `.history`.

**Key decisions** —
- Wrapper, not subclass (composability)
- `_modulate_behavior()` restores base params each step (healthy agent
  always snaps back to base speed — no parameter drift)
- Only speed is modulated (one behavioral dimension, simple to test,
  physiologically motivated)
- `surplus` flag exposed — Brick 4's branch trigger
- `history` of `(x, y, energy, integrity, speed)` — Brick 3's input

**Key tests** — `test_energy_depletion_barren` (starves → slows → stops);
`test_energy_recovery_rich` (recovers in a rich field);
`test_stress_damage` (starvation causes structural loss).

**Consumes** — 1 · **Consumed by** — 3, 4, 5

---

### Brick 3 · Structural Memory

`brick3_structural_memory.py` · 7 tests · **wraps 2**

**Purpose** — Two **non-representational** memory mechanisms:
- **Directional bias** — per-sensor-angle reinforcement, updated by
  Δ(sensed) after each turn
- **Stress priming** — scalar that shifts viability-band thresholds
  earlier on the next encounter

Neither stores a map.  Bias lives in the agent's own response function;
priming shifts Brick 2's own reference points.

**Basis** — Šekrst's *historical coupling* and *plasticity across
time scales*.

**Interface** — `StructuralMemory(regulator, bias_gain, bias_max,
bias_decay, delta_threshold, priming_gain, priming_decay,
priming_band_shift, priming_critical_shift)`.  `.directional_bias`
(per-angle array), `.stress_priming` (scalar).

**Key decisions** —
- Bias indexed by the agent's own sensor slots (non-representational
  — history-of-action, not a map)
- Update uses **Δ(sensed)** not absolute — rewards the *effect* of a
  turn, not its context
- Bias decays every step (`bias_decay=0.99`); adaptive forgetting
- **Sensing amplification**, not action override (preserves Brick 1)
- Priming shifts **band thresholds**, not behavior directly (regulator
  still computes the response)
- Priming accumulates on **stress entry-edge** only (one event per
  excursion)

**Key tests** — `test_directional_regrowth` (trained agent beats fresh
agent in noisy field by ~5.8 units); `test_priming_shifts_slowdown`
(high priming → conserves at higher energy: 0.38 vs 0.19).

**Consumes** — 1, 2 · **Consumed by** — 4, 5, 6, 27, 29, 30

---

### Brick 4 · Branching Controller

`brick4_branching_controller.py` · 12 tests · **wraps a population of 3**

**Purpose** — Promote the singleton agent to a **mycelium**.
A parent branches iff:
```

surplus == True
AND max(bias[non-straight slots]) > bias_threshold
AND rand() < branch_prob

```

Child inherits bias (+ noise, + boost on branch slot) and a fraction of
parent's stress priming.  Parent pays energy.

**Basis** — Šekrst's *morphological plasticity across time scales*
and *transgenerational memory*.

**Interface** — `Mycelium(initial_mem, max_population, branch_prob,
bias_threshold, allow_straight, parent_energy_cost,
child_initial_energy, bias_mutation_std, bias_boost_on_branch,
priming_inheritance)`.  `.agents`, `.dead_agents`, `.tree` (parent→child
map), `.branch_events`, `.total_born`.

**Key decisions** —
- **Straight-ahead bias does NOT branch** — persistence is
  elongation, branching is lateral
- Parent pays `parent_energy_cost`; child starts at
  `child_initial_energy` (equal defaults conserve system energy)
- Bias inherited **in-place** via slice assignment (keeps Brick 3's
  biased-sensing closure live)
- Branch slot gets `+bias_boost_on_branch` (positive feedback on
  branch direction)
- `stress_priming` inherited by fraction (parent stress → child caution)
- `max_population` hard cap

**Key tests** — `test_no_branch_without_bias` (surplus + no bias → no
branching); `test_branch_probability` (branch rate 0.051 vs target
0.05); `test_child_inherits_bias` (exact with `mutation_std=0`);
`test_transgenerational_priming` (child priming = parent × fraction).

**Consumes** — 1, 2, 3 · **Consumed by** — 5, 6, 7, 8, 9, 13, 23

---

### Brick 5 · Transport Layer

`brick5_transport_layer.py` · 13 tests · **wraps 4**

**Purpose** — Add resource + signal protocol over the parent↔child
tree:
- **Energy diffusion** — bidirectional per-edge flow proportional to
  energy gap, with per-edge cap and receiver-side loss
- **Stress signalling** — stressed endpoint raises neighbour's
  `stress_priming`

Both are strictly local.

**Basis** — CMN transport as network-level regulation; real mycelia
move resources independently of where they were absorbed.

**Interface** — `TransportLayer(mycelium, diffusion_rate, loss,
max_per_step, enable_stress_signal, ...)`.  `_edges()` yields live
parent-child pairs.  `step(field, dt)` runs `mycelium.step()`, then
`_transport_energy()`, then `_signal_stress()`.

**Key decisions** —
- **Snapshot-then-apply** for energy transfers (order-independent,
  deterministic tests)
- **Bidirectional flow** driven by gradient
- **Receiver pays loss** (2% default; transport has real cost —
  biologically realistic and stabilizing)
- **Per-agent outflow cap** prevents negatives
- **Dead agents terminate the chain**
- **Stress signal separate from energy** — different timescale,
  different biology

**Key tests** — `test_child_rescued_by_parent` (**key test**: isolated
child dies; transported child survives at I=1.0); `test_convergence`
(chain of 2 converges to common level).

**Consumes** — 4 · **Consumed by** — 6, 7, 10, 11, 12, 13, 15

---

### Brick 6 · Spitzenkörper Emulator

`brick6_spitzenkoerper_emulator.py` · 8 tests · **wraps 5**

**Purpose** — Short-timescale **heading persistence**: the tip
commits to its current direction even when the local gradient gets
noisy.  Strength grows with net energy inflow (a fed agent has reason
to keep moving) and with `stress_priming` (primed agent doesn't dither).

**Basis** — The Spitzenkörper is the vesicle cluster at the hyphal tip
that maintains directional growth.  Physical machinery of commitment.

**Interface** — `SpitzenkoerperEmulator(transport, momentum_alpha,
base_strength, transport_gain, priming_gain, max_strength,
max_correction, inflow_normalization)`.  `.momentum` (dict of
agent_id → heading).

**Key decisions** —
- **Blend formulation** (`raw - s·deviation`), not additive correction
  — blend scales sensor noise by `(1−s)`; correction does not.
  Verified ~3× more effective at reducing heading variance in a noisy
  field
- `max_correction` cap (limits how much momentum can override a real
  gradient signal)
- Momentum is per-agent EMA (no global state)
- Strength grows with `max(0, net_inflow)` (donors don't commit
  harder; recipients do)
- Strength grows with `stress_priming` (primed agents act with less
  hesitancy)
- `_net_inflow` computed **before** transport step (correction
  anticipates incoming energy)

**Key tests** — `test_noisy_field_straighter_path` (path efficiency
+51% in noise, mean over 5 seeds); `test_still_turns_toward_gradient`
(persistence doesn't break chemotaxis).

**Consumes** — 5 · **Consumed by** — 7, 10, 11, 12

---

## Cycle 2 — Maintenance (7–13)

*How does a colony maintain itself?*

Assembly of the first six bricks into one façade, then incremental
extensions: healing, network-scale learning, adaptive conductance,
loops, pruning, and edge-level damage.

---

### Brick 7 · Assembly & Baseline

`brick7_assembly_baseline.py` · 9 tests · **wraps 6**

**Purpose** — Two things: a **`MyceliumForager` façade** composing
Bricks 1–6 behind the same four-method interface as simpler baselines
(`step`, `positions`, `population`, `apply_damage`); and a **benchmark
suite** of four tasks (gradient, patchy, moving-source, damage) with
seed-paired aggregation.

**Basis** — Methodological, not mechanistic.  Brick 7 introduces no
new mechanics.

**Interface** — `MyceliumForager(field, x, y, heading,
initial_energy, consumption_rate, branch_prob, bias_threshold,
max_population, use_emulator)`.  Also `SingleAgent`,
`SingleAgentWithMemory`, `DynamicField`, `run_suite(seeds)`,
`summarize`, `visualize_suite`.

**Key decisions** —
- **Façade, not new algorithm** — `test_singleton_equivalence` proves
  it: with `branch_prob=0` and `use_emulator=False`, matches Brick 3
  stack to 1e-9 on same seed
- **`DynamicField` subclass** of `NutrientField` — adds explicit
  consumption tracking plus source motion.  Depleted spots stay
  depleted even after a source passes back over
- **`_consumed` monotone** — `total_consumed()` is honest harvest
- **`apply_damage` uniform across variants** — same cost metric for
  comparison
- **Damage takes weakest agents first** (pessimistic test)
- **Paired seeds across variants** — within-variant variance honest,
  between-variant comparison apples-to-apples

**Key tests** — `test_singleton_equivalence` (Bricks 1–6 stack bit-identical
to Brick 3); `test_determinism` (same seed → identical result).

**Consumes** — 1–6 · **Consumed by** — 8, 9, 13, 14 (via DynamicField),
35, 36

---

### Brick 8 · Damage & Healing

`brick8_damage_healing.py` · 9 tests · **experiments on 7**

**Purpose** — Test whether the six-brick architecture can recover
from wounds, as an **emergent property** of how branching, transport,
and memory interact.  Three damage patterns (random, clustered,
sector), one healing loop with three metrics (`recovery_time`,
`recovery_ratio`, `wound_repop`), and a frozen-branching control.

**Basis** — Šekrst's resilience-as-criterion; the cleanest control is
`freeze_branching_at_damage=True` (grow normally, then isolate the
branching contribution).

**Interface** — `DamageExperiment(forager, field)` with `warm_up`,
`apply_damage(pattern, fraction, **geometry)`, `heal(max_steps,
target_population, tolerance)`.  `run_damage_recovery(...)` returns
metric dict.

**Key decisions** —
- **Experiment layer, not mechanic** (adds no new dynamics)
- **Three patterns** — random (graceful degradation), clustered
  (routing-around-wound), sector (directional damage)
- **Wound geometry from victim positions**
- **`wound_repop` at recovery end** (did colony regrow *into* wound
  vs *around* it)
- **`freeze_branching_at_damage` flag** — cleanest control

**Key tests** — `test_frozen_branching_cannot_recover` (**key test**:
recovery_time=inf, final_pop ≤ post_damage_pop); `test_wound_repopulation`
(>20% of wound zone repopulated).

**Consumes** — 7 · **Consumed by** — 9, 13

---

### Brick 9 · Network-Scale Learning

`brick9_network_scale_learning.py` · 7 tests · **experiments on 7+8**

**Purpose** — Answer: *does the colony learn, or only the agents
within it?*  Fixed task (same source, same start) repeated across
trials under three memory regimes — `fresh` (rebuild colony each trial),
`reset_memory` (structure persists, memory wiped), `persistent` (both
persist).  The cleanest comparison is `persistent` vs `reset_memory`:
identical colony, identical population, identical positions — only
memory differs.

**Basis** — Tests whether Bricks 3+4+5 interacting produces knowledge
*at the population level*.

**Interface** — `LearningExperiment(source, start, n_trials,
trial_steps, hit_threshold, ...)` with `run(regime)`.
`run_learning_curve`, `run_learning_then_damage`.

**Key decisions** —
- **Teleport colony back to start between trials** (same start each
  trial → task is fixed; only memory varies)
- **`_reset_memory` clears bias + priming + momentum**, not
  energy/integrity (structural state, not memory)
- **Three regimes** — `reset_memory` isolates memory from structure;
  `fresh` is a raw baseline
- **`first_hit` sentinel = `trial_steps`** for "not found"
- **`reset_before_damage` flag** — cleanest control for the
  memory-survival test

**Key tests** — `test_persistent_learns` (**key test**: persistent
trial-2 first_hit < reset trial-2, mean over 3 seeds);
`test_damage_memory_survives` (trained + damaged faster than trained +
reset-memory + damaged).

**Consumes** — 7, 8 · **Consumed by** — 27, 29 (spores inherit bias)

---

### Brick 10 · Adaptive Transport

`brick10_adaptive_transport.py` · 9 tests · **subclasses 5**

**Purpose** — Per-edge **conductance** and flux-driven adaptation.
High-flux edges thicken; idle edges atrophy.  This is the Physarum
model (Fricker §4.7) ported to our tree.

**Basis** — Fricker et al. §4.3 (ability to modify link strengths is
crucial for transport capacity; >4× local efficiency vs uniform).
§4.7 (Physarum: reinforcement of high-flux tubes, decay of low-flux).
§4.3 p5 (winner-take-all — requires parallel paths, arrives with
Brick 11).

**Interface** — `AdaptiveTransportLayer(mycelium, ..., initial_conductance,
conductance_min, conductance_max, reinforce_rate, decay_rate,
flux_threshold)`.  `edge_conductance(p, c)`, `total_conductance()`,
`conductance` dict.  `AdaptiveMyceliumForager` subclasses
`MyceliumForager` swapping adaptive transport in.

**Key decisions** —
- **Subclass `TransportLayer`** — preserves Brick 6's
  `_compute_net_inflow` hook
- **`edge_conductance` read-only** (no auto-init) — decouples "read
  for flux" from "create state entry"
- **Grace period for fresh edges** — initialize to
  `initial_conductance`, only decay from step 2+
- **Reinforce before apply** — conductance state at end of step =
  f(flux that just happened).  Correct positive feedback
- **Auto-cleanup of dead edges**

**Key tests** — `test_reinforcement_high_flux` (exact analytical
value: 1.0 → 1.08); `test_conductance_divergence` (two edges diverge
20× over 50 steps); `test_efficiency_improvement` (adaptive moves
**3.7× more flux** than uniform across 20 steps).

**Consumes** — 1–7 · **Consumed by** — 11, 12, 13, 15

---

### Brick 11 · Anastomosis

`brick11_anastomosis.py` · 12 tests · **subclasses 10**

**Purpose** — Convert the transport graph from a tree to a graph by
allowing spatially-close agents to form **cross-edges** (loops).
This is the structure Fricker et al. describe in §4.2 ("tangential
hyphal fusions or anastomoses occur as the colony develops").

**Basis** — Fricker §4.2 (alpha coefficient, loops, ~0.20 in real
colonies); §4.3 p5 ("several cords competing before one thickens up
sufficiently to achieve dominance"); §4.6 p11 (loops confer resilience).

**Interface** — `AnastomosisTransportLayer(mycelium, ...,
anastomosis_radius=12.0, form_anastomosis_every=1)`.  `.cross_edges`
(set of frozensets), `.alpha_coefficient()` (loops ÷ max loops).
`_edges()` yields tree + cross edges.

**Key decisions** —
- **Cross-edges on transport, not mycelium** — `mycelium.tree` stays
  untouched; memory inheritance (Brick 3), branching lineage (Brick 4),
  momentum inflow (Brick 6) all work
- **`_edges()` overridden to yield tree + cross** — single point of
  change; all downstream code transparently sees cross-edges
- **`cross_edges` as `set[frozenset]`** — symmetric keys; iteration
  deterministic via `sorted` in `_edges()`
- **Initial cross-edge conductance = `min(avg_u, avg_v)`** (paper
  §4.2 p4: "a loop can only be as strong as its weakest endpoint")
- **No pruning here** — Brick 12's job

**Key tests** — `test_alpha_computation` (exact numerical: chain
α=0, 1 cross-edge α=1/3, 2 cross-edges α=2/3);
`test_winner_take_all` (**key test**: direct path reinforces 1.49×
faster than chain in 25 steps — parallel paths finally allow
competition); `test_alpha_grows_over_time` (real colony α > 0.05 in
400 steps).

**Consumes** — 10 · **Consumed by** — 12, 13, 15, 23

---

### Brick 12 · Pruning + Recycling

`brick12_pruning_recycling.py` · 13 tests · **subclasses 11**

**Purpose** — Close the other half of the anastomosis story.  Brick
11 adds loops; Brick 12 removes the ones that don't pay.
Fricker §4.2 p4: "selective loss of connections and thinning out of
the fine mycelium and weaker cords ... recycling of the intervening
redundant material to support further extension."

**Basis** — Fricker §4.2 p4 (alpha transient: rises then plateaus or
falls as redundant loops get pruned — the signature of *self-organized
minimalization*).

**Interface** — `PruningTransportLayer(mycelium, prune_patience=30,
recycle_to_energy=True, recycle_to_edges=False, ...)`.
`.prune_events`, `.total_recycled`, `.alpha_history`.  `_prune_edges()`
called after `super().step()`.

**Key decisions** —
- **Tree edges never pruned** — skeleton stays; memory inheritance,
  branching lineage, momentum inflow all depend on `mycelium.tree`.
  Paper-faithful: the paper's "thinning" is of *fine secondary
  connections*, not the trunk
- **Track low-flux streak per cross-edge only** — dict stays small
- **Counter resets on high flux** (prevents pruning edges that
  momentarily dipped)
- **`_update_conductances` overridden** — tracks low-flux *before*
  calling `super()` (counter reflects this step's flux, not last step's)
- **Prune *after* `super().step()`** — transport step completes,
  then pruning runs
- **`recycle_to_energy=True` default** — paper-faithful: "recycling of
  the intervening redundant material to support further extension"
- **Deterministic** (dict iteration order preserved)

**Key tests** — `test_alpha_drops_after_pruning` (exact numerical:
chain α=1/3 → 0 after cross-edge pruned); `test_tree_edges_never_pruned`
(3 tree edges intact after 50 idle steps); `test_recycle_to_energy`
(pruned material enters incident agents).

**Consumes** — 11 · **Consumed by** — 13, 15

---

### Brick 13 · Length-Thickness Damage

`brick13_length_thickness_damage.py` · 15 tests · **experiments on 5–12**

**Purpose** — Complete Fricker's resilience story with the paper's
**specific damage model**: edge-level breakage ordered by
**length / conductance** ("long, thin links were broken before short,
thick ones," §4.6 p11).  Measure **connected fraction** (Fig 4.6):
material remaining connected to inoculum ÷ total.

**Basis** — Fricker §4.6 p11 (the entire damage model);
§4.6 p11 Fig 4.6 (empirical claim: weighted fungal networks retain
more connected material than uniform fungal / Delaunay / MST).

**Interface** — `EdgeDamageExperiment(forager, field)` with
`connected_fraction()`, `breakage_priority(p, c)`, `apply_damage(fraction)`,
`damage_sweep(fractions)`, `make_uniform()`.  Works on any forager
variant (5, 7, 10, 11, 12) with uniform fallback for Brick 5.

**Key decisions** —
- **Edges broken, not agents** — paper's model: "cord is the
  biologically relevant target"
- **Priority = length / conductance** — paper's exact rule
- **Tree edge breaks → `tree[child_id] = None`** — child becomes
  disconnected root; memory inheritance and branching lineage preserved
- **Uniform fallback for Brick 5** (`edge_conductance` returns 1.0
  if no adaptive dict)
- **`make_uniform()` sets all to `total / n_edges`** — paper's "same
  total construction cost" comparison
- **`_snapshot_graph` / `_restore_graph`** — sweep without re-running
- **`apply_damage` overshoots on last edge** — discrete breaking;
  target is a *lower bound*

**Key tests** — `test_weighted_beats_uniform` (**key test**: weighted
CF=0.75 > uniform shadow CF=0.67 at 30% damage — Fig 4.6 replication);
`test_loops_help` (**key test**: loop CF=0.80 > tree CF=0.67, same
edge broken); `test_damage_order` (highest-priority edge breaks first);
`test_connected_fraction_loop_survives` (triangle: 0-1 break, CF
stays high because 0-2-1 path exists).

**Consumes** — 5–12 · **Consumed by** — 22

---

## Cycle 3 — Communication (14–22)

*How do principals communicate through the substrate?*

A second use of the mycelium: plants as endpoints, signals as a
separate semantic channel, trust, trade, quorum, cascade, and damage-
quorum integration.

---

### Brick 14 · Endpoint Agent

`brick14_endpoint_agent.py` · 17 tests · **no deps on 1–13**

**Purpose** — The conceptual shift: **the mycelium becomes the medium,
the endpoint becomes the agent**.  `PlantEndpoint` attaches to the
substrate at one or more root interfaces, maintains internal state
(carbon, nitrogen, defense readiness), and can emit/sense/receive.

Brick 14 delivers: `SignalRegisters` (per-agent signal concentrations
as a side table), `Species` (channel sensitivities, emission costs,
defense threshold), and `PlantEndpoint` (the principal).

**Basis** — CMNs connect *plants*, not hyphae.  The plant is the
principal; the fungus is the conduit.  "Medium is semantically neutral"
— a chemical signal is just a concentration; its *meaning* is
entirely receiver-side, decoded by species-specific receptors.

**Interface** — `PlantEndpoint(id, roots, species, carbon_reserve,
nitrogen_reserve, defense_readiness)`.  `.attach(substrate)`,
`.emit(registers, channel, amount)` (costly, returns bool),
`.sense(registers, channel)`, `.receive(registers, channel)`,
`.step(dt)`.  `SignalRegisters` with `.get/.add/.set/.channels_at/.step`.
`SPECIES_LIBRARY` with tomato, bean, fern, pine profiles.

**Key decisions** —
- **Signals as a side table, not on agents** (keeps Bricks 1–13
  untouched)
- **`emit` returns bool** — "unaffordable" is a meaningful outcome
- **Cost deducted at emission** — costly signaling is the substrate
  for Brick 16's trust model
- **`per_root = amount / len(roots)`** — multi-root endpoint spreads
  its signal; receiver's `sense` averages across its roots
- **`sense` returns mean × sensitivity** — semantic neutrality
  preserved: medium didn't change the value; species did
- **`receive` = sense + respond** (separate from `sense` — polling vs
  reacting)
- **`receive` threshold is species-specific**
- **`defense_readiness` capped at 1.0**
- **`defense_decay` per step** — active, transient state
- **`attach` validates only** — doesn't modify substrate
- **Root interface is a live agent ID** — works with any forager variant

**Key tests** — `test_species_specific_response` (tomato sensitivity
1.0 vs fern 0.2, same signal → 0.5 vs 0.1);
`test_costly_emit` (5.0 → 4.40 for a 2.0 herbivory emit at cost 0.3);
`test_different_roots_do_not_communicate` (**boundary test**: cross-root
comm is Brick 15's job; currently 0.0); `test_substrate_unchanged`
(mycelium state bit-identical after attach+emit).

**Consumes** — · **Consumed by** — 15, 16, 17, 18, 20, 24

---

### Brick 15 · Signal Field

`brick15_signal_field.py` · 15 tests · **wraps 14**

**Purpose** — Turn `SignalRegisters` (Brick 14) into a propagating
**field**.  Signals now diffuse along the substrate graph — every
edge in `transport._edges()` (Bricks 5, 10, 11, 12) carries signal at
a rate proportional to its **conductance**.  Per-channel decay.

**Basis** — Six candidate CMN pathways — Brick 14 abstracted the
*carrier*; Brick 15 adds the *transport*.  Cross-layer coupling:
Bricks 10–12's topology now affects signal delivery speed.

**Interface** — `SignalField(substrate, diffusion_rate=0.2,
decay_rates=None, default_decay=0.05, max_effective_rate=0.5)`.
Same 5-method interface as `SignalRegisters` (endpoints unchanged).

**Key decisions** —
- **Snapshot-then-apply propagation** (same as Brick 5; order-independent)
- **`effective_rate = min(α·w, 0.5)`** — stability cap; `r>0.5` would
  oscillate for a single edge; saturation at 0.5 (no faster than 1
  edge per step)
- **Per-node outflow scaling** — prevents negative concentrations when
  multiple high-w edges diverge from one node
- **Per-channel decay, propagation shared**
- **Read-only substrate** — never modifies `mycelium.*` or `transport.*`
- **Drop-in for SignalRegisters** — endpoints unchanged
- **Dead agents excluded** (their signal still decays)
- **Tree fallback** — for `Mycelium` (Brick 4) without transport
- **Uniform fallback for conductance** — 1.0 if substrate lacks
  `edge_conductance`

**Key tests** — `test_conductance_affects_speed` (**key test**: w=5
delivers 0.125 at node 3; w=0.5 delivers 0.001 — **125× difference**);
`test_endpoints_communicate_across_roots` (boundary flip: nodes 0 and
4 now communicate); `test_latency_scales_with_path_length`;
`test_substrate_unchanged`.

**Consumes** — 14 · **Consumed by** — 16, 18, 19, 21, 22, 24, 25, 26

---

### Brick 16 · Trust & Cost

`brick16_trust_and_cost.py` · 15 tests · **subclasses 15, extends 14**

**Purpose** — Add **trust** to the protocol layer.  Senders emit
signals that propagate through the substrate (Brick 15).  Now every
signal is **attributed to its sender** via provenance, and every
receiver can compute a **trust score** for each sender.

Three pieces:
- **`ProvenanceSignalField`** — per-sender concentration tracking;
  `delivered_from(node, channel)` returns sender breakdown
- **`TrustModel`** — Welford stats per (sender, channel); Bayesian
  blend of sender consistency and prior; decays without reinforcement
- **`TrustAwareEndpoint`** — endpoint that uses `add_from` on emit and
  trust-weighted `sense`/`receive`

**Basis** — The Ents, formalized: Brick 14 made signals costly;
Brick 16 makes signals **credible**.  A sender that pays consistently
is trusted; a sender whose output varies wildly is discounted.

**Interface** — `ProvenanceSignalField(substrate, ...)` with
`add_from(sender, agent, channel, delta)`, `get_from(...)`,
`delivered_from(agent, channel)`.  `TrustModel(initial_trust=0.5,
prior_weight=2.0, decay_rate=0.01, min_observations=3)` with
`observe(sender, channel, magnitude)`, `trust(sender, channel)`,
`step(dt)`.  `TrustAwareEndpoint(*args, trust_model=None)`.

**Key decisions** —
- **`_provenance` instead of `_data`** — per-sender concentrations
  by structure
- **Bulk diffusion + proportional attribution** — signals diffuse as
  a bulk; provenance follows composition
- **`UNKNOWN_SENDER` for plain `add`** — backward compat; trust model
  skips UNKNOWN
- **Welford online stats** — O(1) memory per (sender, channel);
  numerically stable variance
- **`consistency = 1 / (1 + cv²)`** — normalized variance score;
  cv²=0 → 1.0 (perfectly consistent); cv²=∞ → 0.0 (wildly inconsistent)
- **Bayesian blend with prior_weight** — new senders stay near
  initial; experienced senders get full weight on consistency
- **Trust decays toward initial (not zero)** — "trust has a shelf
  life"; reverts to neutral, not to zero
- **`sense` uses trust-weighted effective signal** — `sum(conc[s] ×
  trust[s]) × sensitivity`

**Key tests** — `test_honest_vs_liar_defense` (**key test**: honest
sends 0.5 → effective 0.462 (triggers defense); liar sends 0.5 →
effective 0.265 (doesn't).  Same raw magnitude, different outcome.
Trust H=0.92, L=0.51); `test_provenance_conserves` (total =
1.000000 across 20 steps).

**Consumes** — 14, 15 · **Consumed by** — 20, 22, 24, 25, 26, 30

---

### Brick 17 · Resource Exchange

`brick17_resource_exchange.py` · 12 tests · **wraps 14**

**Purpose** — Turn signaling into **trade**.  Endpoints offer
resources for other resources; the substrate carries the signals,
gates the delivery, and takes a fee.

Three couplings:
- **Channel-encoded terms** — `trade:carbon:for:nitrogen` at magnitude
  5.0 = "I offer 5 carbon, want 5 nitrogen (1:1)"
- **Trust-gated acceptance** — receiver filters by `min_trust` on the
  trade channel
- **Propagation-gated acceptance** — receiver only accepts proposals
  whose signal has **arrived at its roots**

**Basis** — CMN as a market (Fricker-adjacent literature: carbon–mineral
nutrient–defense signal exchange, fair-trade principle).  Costly
signaling begets credible reception.

**Interface** — `TradeLedger(fee_rate=0.05)` with `register_endpoint`,
`register_proposal(proposer_id, give_r, want_r, amount, step,
expires_in=50)`, `find_pending(field, receiver_roots, step)`,
`execute(pid, acceptor_ep, step)`.  `TradingEndpoint` subclasses
`TrustAwareEndpoint` with `propose_trade`, `evaluate_trades`,
`accept_trade`.

**Key decisions** —
- **Trade signal = channel name + magnitude**
- **Broadcast, not addressed** (real CMN signals broadcast; fungus
  doesn't know who's listening)
- **Trust on `trade:{give}:for:{want}`** — fine-grained: "reliability
  at *this kind* of trade"
- **`find_pending` checks signal arrival** (physical presence, not a
  side lookup)
- **`evaluate_trades` observes first, filters second**
- **Ledger holds endpoint references** (no need for acceptor to know
  proposer)
- **1:1 rate implicit** (simplification; species rate-locking is
  future brick)
- **Cheaper trade-channel emission** (0.05 vs 0.5 default)
- **Fee from each side** (symmetric, on received amounts)
- **Atomic settlement** (both reserves updated together)

**Key tests** — `test_trade_requires_signal_arrival` (**key test**: B
can't accept at step 1; accepts at step 15); `test_trade_requires_trust`
(high `min_trust` blocks untrained); `test_trade_transfers_resources`
(both sides exactly updated); `test_fee_collected` (pool == 0.5 after
5.0-amount trade).

**Consumes** — 14 · **Consumed by** — 20, 25

---

### Brick 18 · Collective Response

`brick18_collective_response.py` · 13 tests · **wraps 14, 15, 17**

**Purpose** — Close the protocol cycle with the emergent collective
property: **group defense**.  When enough endpoints sense the same
signal above a threshold within a time window, a **quorum event**
fires and all participants receive a **collective defense boost**.

Also: **protocol metrics** — delivery ratio, mean latency, energy
per delivery.

**Basis** — Group defense response in real CMNs: connected plants
activate defense genes within 24h (tomato) to 6h (legumes) when one
is attacked.  The mechanism is *collective*.

**Interface** — `QuorumSensor(quorum_threshold=3, signal_threshold=0.15,
window=20, region_radius=None, amplification_boost=0.3)` with
`observe(step, ep_id, position, channel, sensed)`, `apply_boost(event,
endpoint_lookup)`.  `ProtocolMetrics(delivery_window=30)` with
`record_emission`, `record_sense`, `summary`.
`run_collective_defense_scenario(...)` returns
`{metrics, quorum_events, defense_history, ...}`.

**Key decisions** —
- **Distinct endpoints** for quorum count (repeated observations by
  same endpoint don't inflate count)
- **`window` parameter** (signal must be *currently* present in
  enough endpoints)
- **Cooldown** (refractory period)
- **Spatial quorum optional** (`region_radius=None` → global quorum;
  `region_radius=X` → localized)
- **`amplification_boost` is a scalar** (applied to `defense_readiness`
  of all participants, capped at 1.0)
- **Metrics separate from sensor** — metrics measures *delivery*
  (did signal reach?); sensor measures *collective response*
- **Delivery is binary per emission**
- **`record_sense` matches earliest undelivered emission**
- **`energy_per_delivery` = delivered cost / n_delivered**

**Key tests** — `test_emergent_collective_defense` (**key test**:
`received_history` empty for E1–E3 (individual fails); defense_readiness
peaks > 0.2 (quorum succeeds)); `test_individual_alone_fails`
(**control**: `quorum_threshold=99` → defense stays 0; property
genuinely emergent); `test_quorum_spatial` (region_radius constrains
quorum to spatially-local endpoints).

**Consumes** — 14, 15, 17 · **Consumed by** — 19, 21, 22, 26

---

### Brick 19 · Multi-Species Quorum

`brick19_multispecies_quorum.py` · 12 tests · **subclasses 18**

**Purpose** — Extend Brick 18 with **species-specific thresholds**.
Each species has its own quorum threshold — tomato needs 2, pine
needs 5 — so the same signal fires quorums at **different times**
for different species.  Species quorum is **kin-recognition-gated**:
a tomato's observation does not count toward a pine quorum.

**Basis** — Cross-species group defense.  Species vary in their
readiness to respond — **the threshold IS the species' character**.

**Interface** — `SpeciesQuorumSensor(species_quorum_thresholds=None,
cross_species_amplify=False, **kwargs)` (defaults from
`DEFAULT_QUORUM_THRESHOLDS = {"tomato": 2, "bean": 3, "fern": 4, "pine": 5}`).
`.observe_endpoint(step, endpoint, position, channel, sensed)`,
`.apply_boost_species(event, endpoint_lookup)`.
`run_multispecies_quorum_scenario(...)`.

**Key decisions** —
- **Subclass `QuorumSensor`** (preserves Brick 18 interface)
- **Separate `observe_endpoint` (not overriding `observe`)** — backward
  compat for old code paths
- **Species tally via `endpoint.species.name`**
- **`DEFAULT_QUORUM_THRESHOLDS` in Brick 19, not Species** — keeps
  Brick 14's `Species` dataclass unchanged
- **Fallback to `self.quorum_threshold`** for unknown species
- **Cooldown keyed by `(species, channel)`** — each species has own
  cooldown; prevents species from blocking each other
- **`cross_species_amplify` is a sensor-level flag**

**Key tests** — `test_tomato_pine_sequential` (**key test**: same
signal, tomato fires early, pine fires later; Δ ≥ 1 step);
`test_kin_recognition` (tomato fires, pine doesn't with only 2 pines < 5);
`test_cross_species_amplify_boosts_all` (amplify=True → pine defense
> 0.2 when tomato fires; amplify=False → pine defense = 0).

**Consumes** — 18 · **Consumed by** — 21, 22, 26

---

### Brick 20 · Trust-Gated Trade

`brick20_trust_gated_trade.py` · 13 tests · **subclasses 17**

**Purpose** — Make trade **prices** trust-dependent.  Low-trust
proposers overpay; high-trust proposers trade on fair terms.

**Basis** — Mycorrhizal exchanges described as fair-trade systems
— but "fair" terms emerge from relationship history.  The Ents as
economic actors: a pine that has been silent for seasons pays 1.7×
(trust 0.3) for the same trade a tomato gets at 1.1× (trust 0.9).

**Interface** — `PricingLedger(fee_rate=0.05, rate_penalty=1.0,
min_trust=0.3)` with `effective_rate(trust)` (= `1.0 + (1 − trust) ×
penalty`, or None if trust < min_trust), `quote(pid, trust)`,
`execute_with_rate(pid, acceptor_ep, step, rate)`.
`TrustTradingEndpoint` subclasses `TradingEndpoint` with trust-aware
`accept_trade`.

**Key decisions** —
- **Rate formula = 1 + (1-trust) × penalty** (simple, monotonic,
  tunable)
- **Penalty-only (no discount)** — trust=1.0 gets 1.0 rate, never
  below; prevents arbitrage via trust manipulation
- **`min_trust=0.3` separate from Brick 17's `evaluate_trades(min_trust=0.5)`**
  — two gates; users tune each independently
- **Settlement asymmetric**: proposer gives `amount`, receives
  `amount / rate`
- **Fee on both received amounts**
- **`rate_history[proposer]` tracks applied rates**
- **`TrustTradingEndpoint` doesn't override `execute`** — falls back
  to Brick 17 for non-pricing ledgers
- **`accept_trade` checks `isinstance(ledger, PricingLedger)`**
  (polymorphic dispatch)

**Key tests** — `test_trade_executes_with_pricing` (**key test**:
full trade at trust 0.5 — A gives 5C, receives 3.17N (not 5N).
Exact arithmetic verified); `test_effective_want_increases_with_trust`
(**key test**: high trust 0.9 receives 4.52N vs low trust 0.3 receives
2.81N); `test_untrusted_rejected` (trust below 0.3 → "untrusted").

**Consumes** — 16, 17 · **Consumed by** — 21, 25

---

### Brick 21 · Quorum Amplification

`brick21_quorum_amplification.py` · 12 tests · **subclasses 19**

**Purpose** — Two coupled mechanisms:
- **Weighted counting** — partner weight from `PricingLedger.rate_history`
  (Brick 20); reliable partners count up to 2.0 toward quorum;
  trusted partners fire with fewer observations
- **Cascade** — species fire emits a `"cascade"` signal; observing
  cascade reduces *other* species' quorum thresholds for a window

**Basis** — Trust as weight — the economic relationship from Brick 20
feeds back into collective mechanism.  Cascade — group defense isn't
instantaneous across species; one species fires, its signal spreads,
other species lower their own thresholds.

**Interface** — `compute_partner_weight(ledger, endpoint_id,
rate_penalty, bonus)` (module function returning weight in
`[1.0, 1.0 + bonus]`).
`AmplificationQuorumSensor(cascade_enabled=True,
cascade_channel="cascade", cascade_amount=0.3,
cascade_threshold_factor=0.7, cascade_duration=20,
min_distinct_endpoints=1, **kwargs)`.  `.set_partner_weight(ep_id, w)`,
`.mark_cascade_observed(step, endpoint)`.  `run_amplified_quorum_scenario`.

**Key decisions** —
- **`compute_partner_weight` as module-level function** (pure, easy
  to test)
- **Weight from `rate_history` mean** — reliability = `1 − (mean_rate
  − 1) / penalty`, clamped to [0, 1]; weight = `1 + bonus × reliability`
- **Weight in [1.0, 2.0]** (bonus=1.0 default)
- **Threshold applied to WEIGHTED SUM** — replaces `len(distinct) >=
  threshold` with `sum(weights) >= threshold`; backward compat: all
  weights 1.0 → sum ≡ count
- **`min_distinct_endpoints=1`** — safety guard; prevents a single
  very-trusted endpoint (weight 2.0) firing threshold 2.0 alone
- **Cascade reduces threshold, not boosts signal** — cleaner;
  biologically: defense priming reduces response latency, not
  stimulus
- **Cascade detection via `field.get(r, cascade_channel) > 0`**
- **Cascade emitted from each *participant***
- **Cascade skips the firing species** (prevents self-cascade + cooldown
  → immediate refire)
- **`rate_history` optional** — handles missing attribute gracefully

**Key tests** — `test_trusted_partner_fires_alone` (**key test**:
trusted weight 2.0 fires at step 1 with n=1; stranger fires at step 2
with n=2); `test_cascade_reduces_threshold` (**key test**: tomato
fires @2, cascade arrives, pine fires @8; cascade-OFF control: pine
never fires); `test_cascade_emits_signal` (total cascade ~0.9).

**Consumes** — 18, 19, 20 · **Consumed by** — 22, 26

---

### Brick 22 · Damage + Quorum

`brick22_damage_quorum.py` · 11 tests · **experiments on 13, 15, 16, 18, 19, 21**

**Purpose** — Culminating cross-brick test: **does substrate damage
break collective defense?**  Two clusters — tomatoes (fast quorum)
and pines (slow quorum) — separated by a bridge edge.  Signal from a
tomato triggers tomato quorum; cascade propagates to pines.  Break
the bridge → cascade blocked → pines never fire.  Add a cross-edge
(Brick 11) → cascade reroutes → pines fire again.

**Basis** — The culminating claim: the entire 22-brick architecture
is *load-bearing*.  Damage to substrate topology (Brick 13) affects
signal propagation (Brick 15), which affects cascade path (Brick 21),
which affects collective response (Brick 18).

**Interface** — Helper functions (`_build_cluster_substrate`,
`_setup_cluster_scenario`, `_run_scenario`) plus a minimal
`_ClusterForager` wrapper.  Returns same shape as Brick 21's result.

**Key decisions** —
- **`_ClusterForager` wrapper** — minimal interface: `mycelium`
  (agents, tree) + `transport` (edges, conductance, cross_edges).
  All Bricks 13–21 accept this shape without changes
- **Chain topology** (from `_mini_substrate`)
- **Manual cross-edge for loop** — `AnastomosisTransportLayer` with
  `anastomosis_radius=0.001` disables auto-formation; cross-edge
  manually added
- **`break_bridge` via `EdgeDamageExperiment.break_edge`**
- **Uniform conductance 1.0 on all edges** (isolates *topology*
  effect from *conductance* effect)
- **`n_pine=4`** — critical boundary: below 4, pines don't fire even
  with cascade (3 < 3.5); at 4, cascade suffices.  The *exact* boundary
  where cascade is necessary and sufficient

**Key tests** — `test_damage_blocks_pine_quorum` (**key test**: bridge
broken → tomato fires @2, pine events = 0); `test_loop_restores_pine_quorum`
(**key test**: broken bridge + cross-edge → pine fires @9);
`test_cascade_blocked_at_pine_root` (**mechanism test**: after damage,
`field.get(pine_root, "cascade") == 0`); `test_cascade_reaches_via_loop`
(with loop, `field.get(pine_root, "cascade") > 0.01`);
`test_partition_detected` (`connected_component`: 7 → 3 nodes after
bridge break).

**Consumes** — 11, 13, 15, 16, 18, 19, 21 · **Consumed by** — (nothing)

---

## Cycle 4 — Clusters (23–26)

*How do functional units form?*

The equipotential subgraph concept from Zgubič et al. (2026) mapped
onto our substrate.  Four bricks, four layers of cluster attribution:
state, identity, economy, defense.

---

### Brick 23 · Equipotential Substrate Clusters

`brick23_equipotential_clusters.py` · 15 tests · **wrapper**

**Purpose** — Add **functional clusters** to the substrate.  Strongly-
coupled agents (connected by edges whose conductance exceeds a
threshold) share certain state variables exactly — energy,
directional bias, stress priming.  "Cluster" as a new organizational
level between agent and colony.

**Basis** — Equipotential subgraph concept (Zgubič et al. 2026): in
power grids, closed switches create equipotential subgraphs — connected
bus sets sharing voltage and power balance.  The constraint *emerges
from the topology*, not from a learned decision.

**Interface** — `EquipotentialSubstrate(forager, conductance_threshold=3.0,
sync_every=1)` with `find_clusters()` (union-find over strong edges),
`sync_pass()`, `step(field, dt)` (runs `forager.step()` then
`sync_pass()` if `step_count % sync_every == 0`).  `.cluster_history`,
`.sync_log`.

**Key decisions** —
- **Wrapper, not subclass** (works with any forager variant)
- **Union-find for cluster detection** (O(E α(V)))
- **Strong edge = conductance > threshold**
- **Threshold = 3.0 by default** (mid-range for Bricks 10–12)
- **Energy averaged, not summed** (total preserved; democratic)
- **Bias averaged element-wise** (combined response function)
- **Priming averaged** (shared stress history)
- **Idempotent sync** (fixed point of averaging)
- **No signal attribution changes** (Brick 15's provenance untouched
  — that's Brick 24's job)
- **No quorum weighting** (Brick 18's counting untouched — Brick 26's
  job)
- **Clusters of size 1 excluded**

**Key tests** — `test_sync_conserves_energy` (total preserved to 1e-9);
`test_threshold_boundary` (conductance 2.9 < threshold 3.0 → no sync);
`test_cluster_forms_and_dissolves` (clusters appear when conductance
rises, dissolve when it falls); `test_cluster_in_grown_colony` (real
colony develops >1 clusters).

**Consumes** — 10, 11, 12 · **Consumed by** — 24, 25, 26, 28

---

### Brick 24 · Cluster-Level Signal Attribution

`brick24_cluster_signal_attribution.py` · 15 tests · **subclasses 16**

**Purpose** — Complete the "cluster as functional unit" abstraction
from Brick 23.  When any member of a strongly-coupled cluster emits,
the signal is attributed to the **cluster**, not the individual
member.  Trust accumulates per cluster.

**Basis** — The engineering possibility opened by Brick 23: if
clusters are functional units for state, they should be functional
units for *identity* too.  A tomato plant's roots emit defense signal
as a unit, not as individual rootlets.

**Interface** — `ClusterAwareEndpoint(*args, cluster_provider=None,
**kwargs)` (subclasses `TrustAwareEndpoint`).  `.cluster_id()` (returns
`"cluster_{min_members}"` if all roots in same cluster, else `self.id`),
`.is_in_cluster()`, overridden `.emit()` uses `cluster_id()` as sender.

**Key decisions** —
- **Subclass `TrustAwareEndpoint`** — preserves Brick 16 behavior
- **`cluster_provider` optional** — None → behaves like parent
- **Cluster ID = `"cluster_{min(members)}"`** — stable within a run
  (min of member set is deterministic)
- **`all(r in members for r in self.roots)`** — multi-root endpoints
  must have all roots in same cluster; mixed-root endpoints revert to
  `self.id`
- **`cluster_id()` computed dynamically** — recomputes every call;
  correct when clusters change
- **No trust model sharing** — each receiver still has own `TrustModel`
- **No trade integration** — Brick 17 unchanged
- **No quorum integration** — Bricks 18–21 unchanged
- **Emit cost unchanged** (individual pays)

**Key tests** — `test_trust_not_for_individual` (**key test**: E0's
individual trust stays at 0.5 while cluster_0's trust rises to 0.92
over 10 rounds); `test_guilt_by_association` (**key test**: one liar
in cluster → cluster trust 0.687 vs ~0.92 for pure honest);
`test_cluster_dissolution_reverts` (cluster breaks → reverts to
individual identity).

**Consumes** — 14, 16, 23 · **Consumed by** — 25, 30

---

### Brick 25 · Cluster-Level Trade

`brick25_cluster_trade.py` · 14 tests · **subclasses 20**

**Purpose** — Extend cluster attribution (Brick 24) to the economics
layer (Brick 20).  When a cluster member proposes a trade, the ledger
records the **cluster** as proposer.  Trust accumulates per cluster.
Pricing uses cluster trust.  **A liar in a cluster makes the whole
cluster pay higher prices.**

**Basis** — Mycorrhizal fungus trades nutrients with a plant *root
system*, not individual rootlets.  The plant's reputation is the
plant's reputation — if one part signals dishonestly, trust in the
whole plant drops.

**Interface** — `ClusterAwareTradingEndpoint(*args,
cluster_provider=None, **kwargs)` (subclasses `TrustTradingEndpoint`).
`.cluster_id()`, `.is_in_cluster()`, overridden `.emit()` and
`.propose_trade()` use `cluster_id()`.

**Key decisions** —
- **Subclass `TrustTradingEndpoint`** (inherits Brick 17/20 behavior)
- **`cluster_provider` optional**
- **Ledger resolves cluster_id → endpoint via `endpoints` dict** —
  `propose_trade` sets `ledger.endpoints[cluster_id] = self`
- **Individual pays, not cluster** (since Brick 23 syncs energy
  across members, all members have same energy post-sync — "individual
  pays" ≈ "cluster pays" economically; simpler than cluster accounting)
- **Multiple members can propose** (each registers with same
  cluster_id; only last proposer's endpoint used if multiple pending —
  documented limitation)
- **Cluster ID in ledger, not individual ID** (`rate_history` accumulates
  per cluster; trust for cluster affects rate)
- **Emission cost per member** (costly signaling still per-member)

**Key tests** — `test_cluster_trust_used_in_pricing` (trust 0.5 →
rate 1.5); `test_guilt_by_association_affects_price` (**key test**:
pure-honest cluster gets 4.52N; mixed cluster gets 3.17N for same 5C.
Liar costs the entire cluster 30% of its trade value);
`test_isolated_endpoint_unchanged` (no cluster → Brick 20 behavior).

**Consumes** — 17, 20, 23, 24 · **Consumed by** — (nothing yet)

---

### Brick 26 · Cluster Quorum

`brick26_cluster_quorum.py` · 9 tests · **subclasses 21**

**Purpose** — Complete the "cluster as functional unit" abstraction.
Bricks 23–25 made clusters the unit for state, identity, and economy.
Brick 26 makes them the unit for **quorum counting**.  A cluster of 3
tomatoes contributes **one** quorum voice (weighted by cluster trust),
not three.

**Basis** — Quorum sensing as independent-opinion counting.  A colony
of 1 bacterium divided into 100 compartments is still one opinion.
The Lord of the Rings point: having 3 branches of one Ent sense fire
is **one Ent sensing**, not 3.

**Interface** — `ClusterAwareQuorumSensor(*, cluster_provider=None,
min_distinct_clusters=2, **kwargs)` (subclasses
`AmplificationQuorumSensor`).  `._observer_cluster_id(endpoint)`,
`.observe_endpoint(step, endpoint, position, channel, sensed)`,
`._check_species(step, species_name, channel)`.  Event dicts include
`"clusters"`, `"n_clusters"`, `"cluster_weights"` in addition to
Brick 21's fields.

**Key decisions** —
- **Subclass `AmplificationQuorumSensor`** (preserves cascade, weights,
  cooldown, spatial logic)
- **`cluster_provider` optional** (None → all endpoints as size-1
  clusters → Brick 21 behavior)
- **`min_distinct_clusters=2` default** (requires distributed evidence;
  single cluster of any size cannot fire alone)
- **Cluster weight = max of member weights** (most trusted member
  represents the cluster; alternative mean would dilute trust)
- **`partner_weights` keyed by cluster_id** (runner sets
  `set_partner_weight(cluster_id, weight)`)
- **6-tuples in `_species_observations`** (consistent with cluster-aware
  observation; parent 5-tuples handled gracefully)
- **Cascade emitted once per cluster** (not per member; cluster_id
  as cascade sender)
- **Spatial constraint at cluster level**

**Key tests** — `test_cluster_of_3_does_not_fire` (**key test**: 1
cluster of 3 tomatoes → 1 distinct cluster < 2 min → doesn't fire.
**Clustering erodes quorum contribution**);
`test_isolated_fires_at_threshold` (**control**: 3 isolated tomatoes
→ 3 clusters → fires); `test_two_clusters_of_2_fires` (2 clusters of
2 each → 2 distinct, 2 weight → fires).

**Consumes** — 18, 19, 21, 23 · **Consumed by** — (nothing yet)

---

## Cycle 5 — Propagation and Evolution (27–30)

*How does knowledge propagate across colonies?*

Spores as heritable state.  Four bricks, four inheritance modes, one
coherent cycle.

---

### Brick 27 · Spore Dispersal & Serialization

`brick27_spore_dispersal.py` · 16 tests · **no deps on 1–26**

**Purpose** — Add **spore** as a new propagation mechanism.  A spore
is a serialized snapshot of a mycelium's state — learned bias, stress
priming, species reference — that can travel, survive dormancy, and
germinate into a new colony.

**Basis** — Biological spores: dispersal + dormancy + resistance.
Our spore inherits **more than biology**: biological spores carry only
DNA (Darwinian); ours carry DNA *plus acquired characteristics*
(Lamarckian).

**Interface** — `Spore(species, directional_bias, stress_priming,
x, y, parent_id, generation, creation_step=0, viability=1.0,
dormant=True, mutation_accumulated=0.0)` with `.mutate(rate, rng)`,
`.step(dt, active_decay, dormant_decay)`, `.is_viable()`,
`.germinate(initial_energy, noise, speed, heading)`.
`SporeField(active_decay=0.01, dormant_decay=0.0001)` with `.add`,
`.step(dt, nutrient_field, dormancy_threshold)`, `.viable_count`,
`.total`, `.ready_to_germinate(nutrient_field, threshold)`, `.disperse`.
Module helpers: `sporulate(source_mem, spore_field, ...)`,
`germinate_colony(spore, ...)`.

**Key decisions** —
- **Spore = numpy arrays + scalars, not a full StructuralMemory**
  (serializable, minimal, no external refs)
- **Spore carries bias + priming but not conductance/clusters/trust**
  (individual memory is what a single agent can know)
- **Mutation on bias only, not species** (species params are fixed
  per Brick 14 contract)
- **`dormant=True` default** (biologically realistic)
- **Dormancy decay is 100× slower** (active spores metabolize;
  dormant pause)
- **`SporeField.step` sets dormancy from nutrient** (environment-
  responsive — spores in barren areas go dormant, in rich areas wake)
- **`sporulate` requires `energy >= cost`** (costly reproduction)
- **`germinate` returns StructuralMemory, not Mycelium** (single-agent
  unit; caller wraps in Mycelium if desired)
- **`spore.germinated` flag** (one-shot)
- **`spore.dead` when viability ≤ 0**
- **`mutation_accumulated` tracks total drift**
- **`species` optional in `sporulate`** (pure-bias serialization tests)
- **Spore position explicit `(x, y)`** (caller can place anywhere)
- **`disperse()` gaussian jitter**
- **No interaction with substrate edges** (spores are airborne, not
  embedded in the mycelium)

**Key tests** — `test_spore_born_learns_faster` (**key test**:
spore-born agent with parent's bias reaches source in 150 steps
(d=13.9) vs fresh agent (d=42.1).  **Bias is genuinely useful**);
`test_dormant_spore_slow_decay` (dormant 0.995 vs active 0.500 after
50 steps — 100× difference); `test_spore_field_dormancy_from_nutrient`
(barren → dormant, rich → active).

**Consumes** — 1, 2, 3 · **Consumed by** — 28, 29, 30

---

### Brick 28 · Cluster-Aggregate Spores

`brick28_cluster_spores.py` · 13 tests · **subclasses 27**

**Purpose** — Extend spores with **cluster-aggregate inheritance**.
A `ClusterSpore` created from a cluster member carries the **cluster's
mean bias** — not the individual member's bias.

**Basis** — Brick 27's spores inherit *individual* memory.  Brick 28's
spores inherit *collective* memory.  A cluster trained in heterogeneous
conditions produces a compromise spore.

**Interface** — `ClusterSpore(*args, source_cluster=None, **kwargs)`
(subclasses `Spore`).  `sporulate_from_cluster(source_mem,
cluster_provider, spore_field, species, mutation_rate, cost, dormant,
force, x, y)` (module function).  Falls back to individual sporulation
if source_mem is not in a cluster or cluster_provider is None.

**Key decisions** —
- **`ClusterSpore(Spore)` subclass** (only adds `source_cluster` field)
- **`source_cluster` = `f"cluster_{min(members)}"`** (consistent with
  Bricks 24–26)
- **Fallback creates ClusterSpore with `source_cluster=None`** (same
  type for downstream; check `source_cluster is None` to distinguish)
- **Aggregate = mean** (simplest "consensus"; alternative median/trust-
  weighted more sophisticated but harder to test)
- **No clustering of bias directions** (naive mean can cancel opposite
  directions — known limitation for correlated biases)
- **Cost still from source_mem**
- **Generation from source_mem**
- **`parent_id = cluster_id` when from cluster** (lineage: child
  remembers cluster, not individual)
- **Cluster dissolution after sporulation doesn't affect spore**
  (state frozen at sporulation)

**Key tests** — `test_cluster_spore_aggregate_bias` (**key test**:
[1,0,0,0,0] + [0,0,0,0,1] → [0.5,0,0,0,0.5] exactly);
`test_cluster_spore_differs_from_individual` (same setup, different
sporulation mode → different spore bias); `test_dissolution_after_sporulation_frozen`
(spore state frozen when cluster dissolves).

**Consumes** — 3, 23, 27 · **Consumed by** — (nothing yet)

---

### Brick 29 · Selection & Evolution

`brick29_selection.py` · 14 tests · **subclasses 27**

**Purpose** — Add **selection + reproduction** to a spore population —
the missing half of evolution.

Mechanism (one generation):
1. **Evaluate fitness** — `task_fn(spore)` → float
2. **Select** — keep top `selection_fraction` by fitness, kill rest
3. **Reproduce** — from keepers, sample parents with fitness-proportional
   weight, spawn `target_population` children with mutation
4. **Kill keepers** (lineage continues via children; new gen = children)

**Basis** — The missing half of spore semantics: spores that carry
state *unchanged* are checkpoints, not evolution.  Evolution requires
variation (Brick 27's mutate), selection (Brick 29), inheritance
(Brick 27's germinate).  The same `directional_bias` that serves
*online learning* in Brick 3 now serves *phylogenetic learning* in
Brick 29.

**Interface** — `SelectionField(selection_fraction=0.5,
mutation_rate=0.05, rng=None, active_decay=0.01, dormant_decay=0.0001)`
(subclasses `SporeField`) with `evaluate_fitness(task_fn)`,
`_select_keepers(viable, fitness)`, `_reproduce(keepers, fitness, n_children)`,
`step_generation(task_fn, target_population=None)`.  Module helpers:
`fitness_bias2(spore)`, `make_gradient_fitness(source_x, source_y,
start_x, start_y, n_steps, noise_sigma, seed)`,
`make_initial_population(selection_field, n, bias_std, x, y, generation,
rng)`.

**Key decisions** —
- **`SelectionField(SporeField)`** (subclass, not wrapper; user can
  `sel.add(spore)` and `sel.step()` like regular SporeField)
- **`evaluate_fitness` returns `{id(spore): float}`** (Python object
  id is stable within a run; dict lookups O(1))
- **`_select_keepers` sorts by fitness descending** (deterministic)
- **`n_keep = max(1, round(N × selection_fraction))`** (always keeps
  ≥1 keeper; avoids extinction)
- **Fitness-proportional parent sampling** (standard GA; shift fitness
  to positive if needed)
- **Kill keepers after reproduction** (non-overlapping generations)
- **Mutation applied to every child**
- **`generation += 1` on selection field**
- **`target_population` optional** (default = current viable count)
- **`fitness_history` records mean fitness per gen**
- **`mean_bias_history` records per-angle mean bias**
- **`fitness_bias2(spore) = float(spore.directional_bias[2])`** (pure
  mechanics test — fitness = bias[2])
- **`make_gradient_fitness`** returns a task that germinates → moves →
  measures distance
- **Gradient fitness uses child's final distance** (negative sign so
  "higher = better")
- **Child starts at fixed position (50, 20) regardless of spore position**
  (isolates fitness evaluation from spore's stored position)
- **Child starts heading north (π/2)** (source is north, so bias[2]
  helps without needing to turn)
- **RNG threaded through everything** (determinism preserved)

**Key tests** — `test_evolution_improves_fitness` (**key test**: bias[2]
grows 0.04 → 0.82 over 10 generations);
`test_evolution_aligns_bias` (bias[2] reaches 0.82; other biases stay
within ±0.3 of 0); `test_no_mutation_converges` (mutation=0 → std
collapses to 0.001); `test_mutation_preserves_diversity` (mutation=0.1
→ std stays at 0.148); `test_gradient_fitness_responds_to_bias`
(**key test**: high bias[2] spore gets higher fitness in real sim);
`test_evolution_with_real_simulation` (mean distance improves -48.5
→ -33.7 over 4 gens).

**Consumes** — 1, 2, 3, 27 · **Consumed by** — (nothing yet)

---

### Brick 30 · Protocol Serialization

`brick30_protocol_serialization.py` · 15 tests · **subclasses 27, consumes 16**

**Purpose** — Extend spores to carry **protocol-layer state** —
specifically, `TrustModel.trust_scores` (Brick 16).  A spore from a
colony with established trust relationships inherits those
relationships into its child.

**Basis** — **Social Lamarckian inheritance**: the child doesn't just
inherit "how to act" (bias) — it inherits "who to trust" (trust_scores).
A colony's accumulated reputation relationships travel through its
spores.

**Interface** — `serialize_trust_scores(trust_model)`,
`apply_trust_scores(trust_model, trust_scores)`.  `ProtocolSpore(*args,
trust_scores=None, **kwargs)` (subclasses `Spore`) with
`@classmethod from_mem_and_endpoint(mem, endpoint, x, y, species,
mutation_rate, cost, dormant, force)` and `apply_trust_to(trust_model)`.
`germinate_with_trust(spore, endpoint_id, roots, species,
endpoint_class, trust_model, ...)` returns `(mem, endpoint)`.

**Key decisions** —
- **`ProtocolSpore(Spore)` subclass** (only adds `trust_scores` field)
- **Only `trust_scores` serialized, not `stats`** — `stats` is Welford
  evidence (n, mean, m2).  Carrying stats would give child "precise
  evidence" it didn't experience.  `trust_scores` is the *belief*
- **`trust_scores` dict copied, not referenced** (immutability;
  mutating copy doesn't affect original)
- **`from_mem_and_endpoint` takes both objects** (spore captures
  both mem's bias AND endpoint's trust)
- **`apply_trust_to` overwrites existing trust_scores**
- **`germinate_with_trust` creates BOTH mem AND endpoint**
- **Plain `Spore` doesn't have trust_scores** (`isinstance` check
  skips trust application for plain spores)
- **Trust decays naturally via `TrustModel.step()`** (no special
  decay logic in spore)
- **Child's TrustModel is independent of parent's** (copy at
  germination)
- **Spore itself doesn't decay trust during dormancy** (trust is
  "frozen" in the spore; once germinated, TrustModel.step() begins
  decaying it)
- **Mutation doesn't touch trust_scores** (bias mutation is for
  behavioral state; trust mutation is a different concept)
- **No cross-species trust** (trust_scores keyed by `(sender_id,
  channel)` — species-agnostic)
- **No cluster trust in Brick 30** (per-sender trust; cluster trust
  inheritance would be future brick)

**Key tests** — `test_inherited_trust_affects_effective_signal`
(**key test**: child with inherited trust 0.9 in "A" senses 0.45
effective signal; naive child senses 0.25); `test_inherited_trust_decays`
(50 steps → 0.9 → 0.577 via TrustModel.step); `test_child_trust_independent_of_parent`
(modifying child's trust doesn't affect parent's).

**Consumes** — 3, 14, 16, 27 · **Consumed by** — (nothing yet)

---

## Cycle 6 — Environment (31–35)

*What world does the colony operate in?*

Engineering-driven cycle.  No paper demands a multi-resource field —
the motivation is better testbeds, driven by the observation that
Bricks 1–30 were only tested against scalar static fields.

---

### Brick 31 · Multi-Resource Field

`brick31_multi_resource_field.py` · 16 tests · **wraps 1**

**Purpose** — A world with **multiple resource types**.  Agents
(Bricks 1–13) still see scalar nutrient (the sum) — backward compatible.
Endpoints (Bricks 14–30) can sample per-resource quantities, enabling
**meaningful trade**, **allocation decisions**, and **species-specific
foraging**.

**Basis** — CMN literature: real mycorrhizal networks trade *carbon*,
*mineral nutrients* (nitrogen, phosphorus), *water*, and *defense
signals*.  Scalar models can't represent this.

**Interface** — `MultiResourceField(width, height, resolution=1.0,
resources=None, initial=0.0)`.  `.resources` (list of names), `.grid`
(read-only sum), `.sample(x, y, resource=None)` (sum or specific),
`.sample_all(x, y)` (dict), `.consume(x, y, amount, resource=None)`
(proportional or specific; returns actual consumed),
`.add_gaussian(cx, cy, amplitude, sigma, resource=None)` (resource=None
→ all resources), `.add_resource_gaussian`, `.total(resource=None)`,
`.total_all()`, `.resource_grid(resource)`, `.resource_names()`,
`.add_noise(sigma, resource=None, seed=None)`.

**Key decisions** —
- **Wrapper around NutrientFields, not subclass**
- **Default resources = `["carbon", "nitrogen"]`** (matches Brick 17's
  canonical trade pair)
- **`sample(x, y)` returns sum** (backward compat: Bricks 1–13 agents
  operate unchanged)
- **`sample(x, y, resource="carbon")` returns specific**
- **`consume(x, y, amount)` proportional** (backward compat)
- **`consume(x, y, amount, resource="carbon")` specific** (returns
  actual consumed)
- **`add_gaussian` default = all resources** (backward compat)
- **`grid` property is sum (read-only)** — `field.grid[i, j] = 5`
  doesn't work; use `resource_grid(r)[i, j] = 5`
- **`total()` returns sum; `total(resource)` returns specific**
- **`add_noise` helper** (common pattern from Brick 7 tests)
- **`consume` returns actual amount** (NutrientField consumes in-place
  without return; MultiResourceField returns actual consumed)
- **Negative clipping on `add_noise`**

**Key tests** — `test_backward_compat_with_nutrient_agent` (**key test**:
Brick 1 agent reaches x=79.5 from x=20 on MultiResourceField identically
to NutrientField); `test_consume_specific_resource` (consuming carbon
leaves nitrogen at 1e-9 precision); `test_consume_proportional`
(0.3 total → 0.1 C + 0.2 N); `test_meaningful_trade_setup` (carbon
west, nitrogen east — setup for meaningful trade).

**Consumes** — 1 · **Consumed by** — 32, 33, 34, 35, 36

---

### Brick 32 · Terrain & Barriers

`brick32_terrain_field.py` · 16 tests · **subclasses 31**

**Purpose** — Add spatial heterogeneity to the world.  A per-cell
**terrain multiplier** acts as a movement constraint: agents see
reduced signal in hard terrain and zero signal at impassable barriers.

**Basis** — Fricker §4.2: real fungal networks grow in *heterogeneous
soil*.  Some regions are dense/rocky, some are sandy, some are
physically blocked.

**Interface** — `TerrainField(width, height, resolution=1.0,
resources=None, initial=0.0, initial_terrain=1.0)`.  `.terrain(x, y)`
(bilinear sample), `.terrain_grid()` (mutable), `.sample(x, y,
resource=None)` (raw × terrain), `.raw_sample(x, y, resource=None)`
(unmodified), `.consume(x, y, amount, resource=None)` (uses raw),
`.add_barrier_region(cx, cy, radius)`, `.add_terrain_region(cx, cy,
radius, value)`, `.add_barrier_segment(x1, y1, x2, y2, thickness=3.0)`,
`.set_terrain(x, y, value)`.

**Key decisions** —
- **Terrain multiplies `sample()`** — agents see terrain-modified
  signal (natural barrier routing without modifying Brick 1)
- **`raw_sample()` separate** — Bricks that need raw (consumption,
  propagation analysis) can query explicitly
- **`consume()` uses raw** — terrain is a *movement* barrier, not a
  *resource* barrier
- **Backward compat via terrain=1.0 default** (TerrainField with no
  barriers = MultiResourceField)
- **Terrain sampling is bilinear** (smooth transitions)
- **`add_barrier_segment` uses distance-to-line-segment** (vectorized;
  O(N²) but fast)
- **Thickness in coordinate units** (thickness=3 → ~3-cell wide)
- **Barriers are terrain=0** (no separate "barrier" concept)
- **`add_terrain_region` sets arbitrary values** (enables "hills and
  valleys")
- **No auto-detection of impassable cells** (agent behavior is purely
  through signal reduction)

**Key tests** — `test_sample_is_terrain_modified` (**key test**:
raw=10, terrain=0.5 → sample=5.0); `test_agent_routes_around_barrier`
(**key test**: Brick 1 agent reaches (60.9, 55.3) from (40, 50) around
barrier at x=49–51); `test_agent_blocked_by_full_wall` (**key test**:
full wall blocks agent; ends at x=47.5 after 300 steps);
`test_backward_compat_agent` (identical to MultiResourceField).

**Consumes** — 1, 31 · **Consumed by** — 33, 34, 35, 36

---

### Brick 33 · Temporal Dynamics

`brick33_temporal_field.py` · 19 tests · **subclasses 32**

**Purpose** — Make the world **change over time**.  Four temporal
mechanisms:
1. **Seasonal oscillation** — per-resource sample multiplier oscillating
   as `1 + amplitude * sin(2π*time/period + phase)`
2. **Regeneration** — consumed resource regrows toward baseline
   (one-way: only pulls up, never removes excess)
3. **Moving sources** — gaussian sources drift with velocity (vx, vy)
4. **Stochastic events** — random gaussian additions at `rate*dt` per step

**Basis** — Bricks 1–32 model a *static* world.  Agents can solve
static fields by pure gradient ascent — memory (Brick 3) is nearly
pointless.  Fricker §4.2: real mycelia grow in *dynamic* environments.
Šekrst's memory criterion only becomes meaningful when the world *changes*.

**Interface** — `TemporalField(width, height, resolution=1.0,
resources=None, initial=0.0, initial_terrain=1.0)`.  `.time` (property),
`.step_time(dt=1.0)` (advance time, apply all effects),
`.set_season(resource, period, amplitude, phase)`, `.clear_season`,
`.seasonal_factor(resource)`, `.enable_regeneration(resource, rate,
baseline_grid)`, `.disable_regeneration(resource)`,
`.add_moving_source(cx, cy, amplitude, sigma, vx, vy, resource)`,
`.moving_source_position(source_id)`, `.add_stochastic(resource,
rate, magnitude_std, seed)`, `.clear_stochastic(resource)`.

**Key decisions** —
- **`step_time(dt)` separate from `agent.step()`** (agents control
  when they move; world controls when it changes)
- **`time` read-only property**
- **Seasonal is a sample-time multiplier** (like terrain — perception-
  only; grid state unchanged)
- **Seasonal formula: `1 + amplitude * sin(2π*time/period + phase)`**
- **`raw_sample` excludes seasonal**
- **Regeneration is one-way** (grid moves toward baseline only if
  below it; excess from moving sources / stochastic is preserved)
- **`alpha = min(1.0, rate * dt)`** (prevents overshoot)
- **Regeneration baseline captured at enable time**
- **Moving sources computed as `grid += (new_gauss - old_gauss)`**
  (incremental — only the moving source's footprint changes)
- **Stochastic is Poisson-like** (if `rate*dt >= 1`, applies `floor(rate*dt)`
  events; otherwise 1 event with probability `rate*dt`)
- **Stochastic events are random positions**
- **`seed` parameter on `add_stochastic`** (deterministic RNG)
- **No interaction between regeneration and moving sources**
- **Terrain × seasonal in `sample()`** (both perception multipliers
  compose multiplicatively)
- **No automatic `step_time` from `agent.step()`**

**Key tests** — `test_seasonal_sample_oscillates` (**key test**:
sample 10 → 15 → 10 → 5 across quarter-periods; formula
`1 + amp*sin(2π*t/period + phase)` exact to 1e-6);
`test_regeneration_restores` (**key test**: depleted 0.25 → restored
10.0 after 10 time units at rate=0.1); `test_regeneration_oneway`
(excess above baseline preserved);
`test_moving_source_sample_shifts` (**key test**: old position drops
10.0 → 8.8, new position rises 8.8 → 10.0).

**Consumes** — 1, 32 · **Consumed by** — 34, 35, 36

---

### Brick 34 · Environmental Hazards

`brick34_hazard_field.py` · 18 tests · **subclasses 33**

**Purpose** — Add **spatially and temporally bounded hazards** to the
world:
- **Fire**: blocks terrain, permanently consumes resources in region
- **Flood**: blocks terrain temporarily, resources intact
- **Drought**: reduces sample multiplier temporarily
- **Blight**: spreads over time, damages agent integrity

**Basis** — Bricks 1–33 have a *safe* world.  All damage has been
experimenter-imposed (Bricks 8, 13, 22).  Brick 34 lets damage emerge
*from the world itself*.  **The colony faces a world with teeth.**

**Interface** — `Hazard(id, kind, cx, cy, radius, start_time, duration,
**params)` (dataclass) with `.is_active(time)`,
`.current_radius(time)`, `.covers(x, y, time)`, `.damage_rate()`.
`HazardField(width, height, resolution=1.0, resources=None,
initial=0.0, initial_terrain=1.0)` (subclasses `TemporalField`) with
`.add_fire(cx, cy, radius, duration, start_time=None, damage_rate=0.02)`,
`.add_flood(...)`, `.add_drought(cx, cy, radius, duration, severity=0.5,
...)`, `.add_blight(cx, cy, radius, duration, spread_rate=0.0,
damage_rate=0.1)`, `.remove_hazard(id)`, `.step_time(dt=1.0)`,
`.damage_agents(agents, dt=1.0)` (direct damage),
`.hazards_at(x, y)`, `.all_hazards()`, `.active_hazards()`,
`.hazard_summary()` (JSON-serializable state).

**Key decisions** —
- **Hazards as perception mods, not movement blocks** — preserves
  architecture invariant: agents pull from field.  Fire "starves"
  agents rather than "killing" them — via Brick 2's viability
- **Fire permanently consumes resources (`grid=0`)** — burns are
  permanent; also updates `_regen` baseline so regeneration doesn't
  restore fire damage
- **Fire + Flood set `terrain=0` in region (perceptual block)** —
  reuses Brick 32's terrain pattern
- **Drought multiplies `sample` by `severity`** (allows partial
  perception)
- **Blight spreads via `current_radius(time)`** (no state mutation
  for spread; computed dynamically)
- **Direct damage via `damage_agents(agents, dt)`** (opt-in; doesn't
  couple field to agent type)
- **`damage_agents` tries multiple integrity attribute patterns**
  (`agent.regulator.integrity` → `agent.integrity`)
- **Hazards stack multiplicatively** (fire + drought → terrain=0,
  sample=0; two droughts → severity multiplied)
- **`start_time=None` defaults to current `time`**
- **`remove_hazard(id)` for programmatic removal**
- **`hazard_summary()` for external inspection** (returns list of
  dicts — JSON-serializable; enables external tools)
- **No persistence/save/load** at field level
- **`_burn_region` re-burns every step** (idempotent 0→0 no change;
  ensures resources can't regrow via regeneration during fire)
- **`damage_agents` doesn't propagate to endpoints automatically**
  (caller chooses)
- **No implicit `damage_agents` call in `step_time`** (separate concern)

**Key tests** — `test_fire_consumes_resources_permanently` (**key
test**: raw 10.0 → 0.0 during fire, stays 0 after fire expires);
`test_fire_is_time_bounded` (fire expires, terrain restored, outside
unaffected); `test_blight_spreads` (**key test**: radius 5 → 35 in
15 steps; catches agent at distance 30); `test_multiple_hazards_stack`
(fire + drought at same point: terrain=0 wins);
`test_hazard_summary` (full state dict returned for external
inspection).

**Consumes** — 1, 33 · **Consumed by** — 35, 36

---

### Brick 35 · World Simulation Control Console

`brick35_world_control.py` · 26 tests · **wraps 31–34 (all fields)**

**Purpose** — **The single entry point for the entire simulation.**
A `WorldConfig` serializes every environment parameter.  A
`WorldControl` drives the field with a single `time_scale` parameter.
A `WorldMetrics` tracker records what happened.

**Basis** — Engineering-driven: "change the variables and run for
longer times, shorter times, faster times or slower times, and there
is just one parameter."

**Interface** —
- `WorldConfig` (dataclass): `width, height, resolution, dimensions`
  (2D now, 3D reserved), `resources`, `initial_nutrient`,
  `initial_terrain`, `gaussian_sources`, `barriers`, `terrain_regions`,
  `seasons`, `regeneration`, `moving_sources`, `stochastic`, `hazards`,
  `time_scale`, `random_seed`.  Methods: `.to_dict()`, `.from_dict(d)`,
  `.to_json()`, `.from_json(s)`.
- `build_field(config)` → `HazardField`.
- `WorldMetrics`: `.time_elapsed`, `.steps_run`, `.hazards_fired`,
  `.resource_history`, `.active_hazard_history`, `.record_step(field,
  dt)`, `.summary()`.
- `WorldControl(config, auto_hazard_damage=True)`: `.step(dt)`,
  `.run(n_steps, dt)`, `.run_with_agents(agents, n_steps, dt)`,
  `.set_time_scale(scale)`, `.add_hazard(kind, cx, cy, radius,
  duration, start_time, **params)`, `.remove_hazard(id)`, `.reset()`,
  `.get_field()`, `.snapshot()`, `.get_report()`.
- Scenario templates: `scenario_empty()`, `scenario_seasonal_carbon()`,
  `scenario_fire_test()`, `scenario_full()`.
- `sweep_config(base_config, param_sweeps)` (dotted paths supported).

**Key decisions** —
- **`WorldConfig` is a dataclass** (`__init__`, `asdict` for
  serialization; all fields have defaults)
- **`dimensions` field defaults to 2; raises NotImplementedError for 3**
  (honest limitation; 3D would require refactoring all fields)
- **`build_field` as standalone function** (pure: config → field)
- **Config sources in flat dict lists** (JSON-friendly, no tuple/pair
  encoding issues)
- **`start_time=None` on hazards defaults to build time**
- **`time_scale` on `WorldConfig` AND `WorldControl`** (config sets
  initial scale; `set_time_scale` changes runtime)
- **`run_with_agents` auto-applies hazard damage by default**
  (`auto_hazard_damage=False` disables it)
- **`WorldMetrics` is passive** (only records, never modifies field;
  separate concern from control)
- **`hazards_fired` tracks transition from inactive → active** (event
  log, not count)
- **`resource_history` records full totals per step** (enables
  post-hoc consumption analysis)
- **`snapshot()` is lightweight** (config + metrics + step count; full
  grid state NOT saved — use `reset()` for full state recovery)
- **No `full_snapshot()`** (honest: field state with conductances,
  cross_edges, regen baselines, RNG states is complex; replay from
  config is cleaner)
- **`reset()` rebuilds from config** (deterministic — same seed → same
  field)
- **`sweep_config` supports dotted paths** (`"seasons.carbon.period":
  [20, 50, 100]` traverses nested dicts)
- **Scenario templates as functions** (`scenario_full()` returns fresh
  `WorldConfig` each call)
- **`get_field()` exposes raw field**
- **No global `WorldControl` singleton** (multiple simultaneous
  simulations possible)
- **`dimensions` field in config but only 2D works** (placeholder for
  future 3D support)

**Key tests** — `test_time_scale` (`time_scale=2.0` → `step(1.0)`
advances by 2.0); `test_time_scale_zero` (`time_scale=0.0` → paused);
`test_run_with_agents` (**key test**: agent moves 20 → ~79 in 200
steps); `test_backward_compat_default` (**key test**: default config
→ field bit-identical to `HazardField(100, 100)`);
`test_parameter_sweep` (**key test**: `sweep_config` yields 3 configs
with different scales); `test_get_report` (report contains all
expected sections).

**Consumes** — 31–34 · **Consumed by** — 36

---

## Cycle 7 — 3D Extension (36–37)

*What about 3D?*

Subclasses of the 2D field classes with keyword-only `z=0.0` additions
for full backward compatibility.

---

### Brick 36 · 3D Field Support

`brick36_3d_support.py` · 15 tests · **subclasses 31–35**

**Purpose** — Extend the environment stack (Bricks 31–35) to support
**3D worlds**.  Every field class gets a 3D subclass.  `WorldConfig`
gains a `depth` parameter.  `build_field_3d` dispatches on `dimensions`.

**Basis** — Engineering-driven: "dimensions, 2 or 3, all these could
be parameters that would be subject to control with some world
simulation control console."

**Interface** — `NutrientField3D(width, height, depth, resolution,
initial)` with trilinear `sample(x, y, *, z=0.0)`,
`consume(x, y, amount, *, z=0.0)`, `add_gaussian(cx, cy, amplitude,
sigma, *, z=0.0)`, `total_nutrient()` (3D sum).
`MultiResourceField3D` (3D multi-resource).  `TerrainField3D` (3D
terrain, sphere or cylinder barriers).  `TemporalField3D` (3D moving
sources with `vz`; 3D stochastic).  `Hazard3D(Hazard)` (3D sphere
`.covers(x, y, time, z=0.0)`); `HazardField3D(TemporalField3D)` with
`add_fire(..., cz=0.0)`, `add_flood`, `add_drought`, `add_blight`,
`.hazards_at(x, y, z=0.0)`.  `WorldConfig3D(_BaseConfig)` with
`depth: float = 0.0` (post-init sets dimensions=3 if depth > 0).
`build_field_3d(config)` (dispatches on dimensions: 2D → base
build_field; 3D → `HazardField3D`).  `WorldControl3D(_BaseControl)`
with `build_field_3d` dispatch.

**Key decisions** —
- **Subclasses of 2D classes** (inherit all methods; override only
  dimension-specific ones)
- **`z` as keyword-only arg** (backward compat; 3D callers use
  `z=25` explicitly)
- **Trilinear interpolation** (direct 3D analog of 2D bilinear; 8
  corners, weights multiply)
- **`_fields` replaced in 3D subclass `__init__`** (parent's init
  creates 2D NutrientFields; subclass replaces with 3D)
- **Spherical barriers (`cz=None` → cylinder)** (`cz=None` means "apply
  to all z"; `cz=<float>` means sphere)
- **3D moving sources use `cz`, `vz`** (additional keyword args)
- **`Hazard3D` separate class** (`Hazard.covers(x, y, time)` has 3
  args; `Hazard3D.covers(x, y, time, z=0.0)` has 4; separate class
  keeps signatures clean)
- **`_agent_position` returns 3-tuple** (`HazardField3D` overrides to
  include z; handles both `HyphalAgent` (no z) and `HyphalAgent3D`)
- **`__post_init__` sets dimensions** (`WorldConfig3D(depth=50)` →
  `dimensions=3` automatically)
- **`build_field_3d` dispatches** (same call site works for 2D and
  3D configs)
- **`WorldControl3D` doesn't call `super().__init__`** (parent's init
  calls parent's build_field (2D only); override does full setup with
  3D dispatch)
- **`reset()` re-runs `build_field_3d`**

**Key tests** — `test_nutrient_3d_sampling` (3D sample at z=50 = 10.0;
at z=0 = 0.0); `test_terrain_3d` (sphere barrier at cz=50 blocks z=50,
not z=0); `test_hazard_3d_sphere_boundary` (point at z=55 in radius 10
covered; z=65 outside); `test_backward_compat_2d` (depth=0 → 2D field);
`test_2d_agent_on_3d_field` (**key test**: Brick 1 agent chemotaxes on
3D field via z=0 slice).

**Consumes** — 31–35 · **Consumed by** — 37

---

### Brick 37 · 3D Agent

`brick37_agent_3d.py` · 16 tests · **standalone (analog of 1)**

**Purpose** — Deliver the **3D agent** that makes 3D worlds navigable.
Combined with Brick 36, `dimensions=3` is now fully functional.

A `HyphalAgent3D` has 3D position `(x, y, z)`, 3D unit-vector heading,
6 cardinal sensor directions by default, trilinear sample/consume at
full position, 3D movement, and full compatibility with
`WorldControl3D.run_with_agents`.

**Basis** — Engineering-driven: `dimensions=3` needs 3D agents to
navigate.  2D agents on 3D fields are limited to z=0 slice.

**Interface** — `HyphalAgent3D(x, y, z, heading=None, speed=0.5,
sensor_distance=2.0, sensor_directions=None, turn_rate=0.3, noise=0.1,
consumption_rate=0.01)`.  `.heading` (unit vector), `.trace` (list of
`(x, y, z)`), `.sense_gradient(field)`, `.step(field, dt)`,
`.position()` (returns 3-tuple).

**Key decisions** —
- **Standalone class, not subclass of `HyphalAgent`** (Brick 1's
  `HyphalAgent` has `heading` as angle and 2D position; subclassing
  would require overriding most of the class)
- **Heading as 3D unit vector** (simplest 3D orientation; no
  azimuth/elevation math; normalized on set)
- **6 cardinal sensors by default** (simple, symmetric; users can pass
  custom `sensor_directions` for spherical patterns)
- **`sense_gradient` returns direction (not relative angle)** (3D
  relative angles are awkward; return the direction the agent should
  turn toward; consistent naming with Brick 1 but different semantics
  — documented)
- **Blend-based turning** (`heading = normalize((1 - turn_rate) *
  heading + turn_rate * target)`; smooth turns)
- **Noise applied to heading vector, then re-normalized** (prevents
  heading from drifting non-unit length)
- **`hasattr(field, 'depth')` detects 3D field** (clean 2D/3D field
  discrimination)
- **`_sample_at` / `_consume_at` helpers** (encapsulate 2D-vs-3D field
  branching)
- **`sensor_distance=2.0`** (same default as Brick 1)
- **`consumption_rate=0.01`** (same default as Brick 1)
- **`trace` records `(x, y, z)` tuples** (compatible with Brick 1's
  trace format, 3-tuples)
- **`.position()` convenience method**
- **No `ViabilityRegulator` wrapping** (like Brick 1, standalone; user
  wraps in `ViabilityRegulator` — verified by
  `test_3d_agent_with_viability_regulator`)
- **No boundary clamping** (`field.sample` clips internally)
- **Compatible with `WorldControl3D.run_with_agents`** (no changes to
  Brick 36 needed; `_agent_position` already handles 3D agents via
  `getattr(agent, 'z', 0.0)`)

**Key tests** — `test_agent_reaches_3d_source` (**key test**: agent
reaches (50, 50, 50) from (20, 50, 20) in 400 steps; z > 40);
`test_2d_agent_cannot_detect_z_source` (**key test**: 2D Brick 1
agent on 3D field sees 0.0012 signal (vs 10.0 peak at z=50).  **z=50
source invisible**); `test_agent_respects_3d_barrier` (**key test**:
sphere barrier at (50, 50, 50); agent ends at x=82.1);
`test_3d_agent_with_world_control` (**key test**: `WorldControl3D.run_with_agents`
moves agent to z>30); `test_2d_agent_still_works_on_3d_field` (**key
test**: Brick 1 agent operates on Brick 36 3D field at z=0 slice).

**Consumes** — 1, 36 · **Consumed by** — (nothing)

---

## Composition summary
```

CYCLE 1 — GROWTH
Brick 1  Hyphal Agent              → 4 tests
Brick 2  Viability Regulator       → 7 tests   (wraps 1)
Brick 3  Structural Memory         → 7 tests   (wraps 2)
Brick 4  Branching Controller      → 12 tests  (population of 3)
Brick 5  Transport Layer           → 13 tests  (wraps 4)
Brick 6  Spitzenkörper Emulator    → 8 tests   (wraps 5)
────
51

CYCLE 2 — MAINTENANCE
Brick 7  Assembly & Baseline       → 9 tests   (façade + benchmarks)
Brick 8  Damage & Healing          → 9 tests   (experiments on 7)
Brick 9  Network-Scale Learning    → 7 tests   (experiments on 7+8)
Brick 10 Adaptive Transport        → 9 tests   (subclasses 5)
Brick 11 Anastomosis               → 12 tests  (subclasses 10)
Brick 12 Pruning + Recycling       → 13 tests  (subclasses 11)
Brick 13 Length-Thickness Damage   → 15 tests  (experiments on 5–12)
────
74

CYCLE 3 — COMMUNICATION
Brick 14 Endpoint Agent            → 17 tests  (attaches to substrate)
Brick 15 Signal Field              → 15 tests  (propagates signals)
Brick 16 Trust & Cost              → 15 tests  (provenance + trust)
Brick 17 Resource Exchange         → 12 tests  (trade + fee)
Brick 18 Collective Response       → 13 tests  (quorum + metrics)
Brick 19 Multi-Species Quorum      → 12 tests  (species-aware quorum)
Brick 20 Trust-Gated Trade         → 13 tests  (pricing from trust)
Brick 21 Quorum Amplification      → 12 tests  (weights + cascade)
Brick 22 Damage + Quorum           → 11 tests  (damage ↔ quorum)
────
120

CYCLE 4 — CLUSTERS
Brick 23 Equipotential Clusters    → 15 tests  (attaches to substrate)
Brick 24 Cluster Signal Attribution → 15 tests (subclasses 16)
Brick 25 Cluster-Level Trade       → 14 tests  (subclasses 20)
Brick 26 Cluster Quorum            → 9 tests   (subclasses 21)
────
53

CYCLE 5 — PROPAGATION + EVOLUTION
Brick 27 Spore Dispersal           → 16 tests  (novel mechanism)
Brick 28 Cluster-Aggregate Spores  → 13 tests  (subclasses 27)
Brick 29 Selection & Evolution     → 14 tests  (subclasses 27)
Brick 30 Protocol Serialization    → 15 tests  (subclasses 27)
────
58

CYCLE 6 — ENVIRONMENT
Brick 31 Multi-Resource Field      → 16 tests  (wraps 1)
Brick 32 Terrain & Barriers        → 16 tests  (subclasses 31)
Brick 33 Temporal Dynamics         → 19 tests  (subclasses 32)
Brick 34 Environmental Hazards     → 18 tests  (subclasses 33)
Brick 35 World Simulation Console  → 26 tests  (wraps 31–34)
────
95

CYCLE 7 — 3D EXTENSION
Brick 36 3D Field Support          → 15 tests  (subclasses 31–35)
Brick 37 3D Agent                  → 16 tests  (standalone)
────
31

TOTAL:                                  482

```

---

## Emergent properties

~64 properties, grouped by the cycle that produces them.  Each has a
falsifiable control (a test that fails when the mechanism is removed).

### Cycle 1–2 (Growth + Maintenance) — 10 properties

| Property | Bricks | Evidence |
|---|---|---|
| Decentralized regulation | 4 + 5 | Brick 7 patchy-field benchmark |
| Committed anticipation | 6 (+ 5) | Brick 7 moving-source benchmark |
| Wound recovery | 1–6 | Brick 8: full stack recovers, frozen-branching cannot |
| Distributed network memory | 3 + 4 + 5 | Brick 9: persistent > reset at trial 2; survives 30% damage |
| Self-organizing conductance | 5 + 10 | Brick 10: 3.7× flux improvement; gradient divergence |
| Loop topology | 4 + 5 + 11 | Brick 11: alpha > 0.15; exact 1/3, 2/3 on controlled graphs |
| Winner-take-all divergence | 10 + 11 | Brick 11: direct path reinforces 1.49× faster than chain |
| Self-minimizing topology | 11 + 12 | Brick 12: alpha drops 1/3 → 0 on idle cross-edge |
| Weighted-beats-uniform resilience | 10 + 13 | Brick 13: weighted CF=0.75 > uniform shadow CF=0.67 |
| Loop-driven resilience | 11 + 13 | Brick 13: loop CF=0.80 > tree CF=0.67 |

### Cycle 3 (Communication) — 12 properties

| Property | Bricks | Evidence |
|---|---|---|
| Topology-dependent signal delivery | 10 + 11 + 12 + 15 | Brick 15: 125× speed difference between w=5 and w=0.5 |
| Trust-weighted signaling | 14 + 15 + 16 | Brick 16: same 0.5 → 0.462 vs 0.265 based on trust |
| Trust- and topology-gated trade | 10 + 11 + 15 + 16 + 17 | Brick 17: trade requires arrival + trust + reserves |
| Collective defense (quorum) | 14 + 15 + 18 | Brick 18: individual=0, quorum=0.3; control fails |
| Species-staggered quorum timing | 14 + 15 + 18 + 19 | Brick 19: tomato@2, pine@8 |
| Cross-species broadcast vs local | 18 + 19 | Brick 19: amplify False vs True; pine defense 0.00 vs 0.30 |
| Trust-as-price | 16 + 17 + 20 | Brick 20: trust 0.9 → rate 1.1; 0.3 → 1.7 |
| Trust-gated trade rejection | 16 + 17 + 20 | Brick 20: trust < min_trust → rejected |
| Trusted-partner quorum acceleration | 16 + 17 + 20 + 21 | Brick 21: trusted@1 vs stranger@2 |
| Cross-species cascade wake-up | 14 + 15 + 18 + 19 + 21 | Brick 21: tomato@2 → pine@8 via cascade |
| Substrate damage defeats collective defense | 13 + 15 + 18 + 21 + 22 | Brick 22: pine events=0 with broken bridge |
| Loop topology restores collective defense | 11 + 13 + 15 + 21 + 22 | Brick 22: pine fires @9 with loop |

### Cycle 4 (Clusters) — 8 properties

| Property | Bricks | Evidence |
|---|---|---|
| Functional clusters | 10 + 11 + 12 + 23 | Brick 23: strongly-coupled agents share state exactly |
| Cluster-as-unit coordination | 23 + (downstream) | Brick 23: post-sync cluster members identical |
| Guilt by association | 16 + 23 + 24 | Brick 24: 1 liar in cluster → cluster trust 0.69 (vs 0.92) |
| Cluster economic identity | 17 + 20 + 23 + 24 + 25 | Brick 25: proposal proposer=cluster_0; rate_history keyed by cluster |
| Guilt-by-association price effect | 16 + 20 + 24 + 25 | Brick 25: pure-honest cluster gets 4.52N; mixed 3.17N |
| Clustering erodes quorum contribution | 18 + 23 + 26 | Brick 26: 3 isolated → fires; 3 clustered → doesn't |
| Distributed defense requirement | 23 + 26 | Brick 26: quorum requires ≥ 2 distinct clusters, not ≥ 2 endpoints |
| Cluster dissolves under damage | 13 + 23 | Brick 23: damage breaks clusters; damage can *enable* quorum firing |

### Cycle 5 (Propagation and Evolution) — 13 properties

| Property | Bricks | Evidence |
|---|---|---|
| Lamarckian inheritance | 3 + 27 | Brick 27: spore carries acquired bias; child inherits exactly or with variation |
| Transfer learning across substrates | 3 + 9 + 27 | Brick 27: spore-born d=13.9 vs fresh d=42.1 |
| Dormancy as survival strategy | 1 + 27 | Brick 27: dormant 0.995 vs active 0.500 after 50 steps |
| Environment-responsive dormancy | 1 + 27 | Brick 27: same spore dormant in barren, active in rich |
| Consensus inheritance | 3 + 23 + 27 + 28 | Brick 28: two members with distinct biases → spore carries mean |
| Collective memory transfer | 23 + 28 | Brick 28: cluster's aggregate bias becomes heritable |
| Bias evolution toward fitness | 3 + 27 + 29 | Brick 29: bias[2] grows 0.04 → 0.82 over 10 gens |
| Phylogenetic learning | 3 + 27 + 29 | Brick 29: mean distance -48.5 → -33.7 over 4 gens |
| Mutation-evolution trade-off | 27 + 29 | Brick 29: mutation=0 → std=0.001; mutation=0.1 → std=0.148 |
| Reputation inheritance | 16 + 27 + 30 | Brick 30: parent's trust_scores → child's TrustModel; exact copy |
| Social Lamarckian inheritance | 3 + 16 + 27 + 30 | Brick 30: child inherits both bias AND trust |
| Inherited trust affects behavior | 16 + 30 | Brick 30: inherited trust 0.9 → effective 0.45; naive → 0.25 |
| Trust decays across generations | 16 + 30 | Brick 30: 0.9 → 0.577 after 50 steps |

### Cycle 6 (Environment) — 16 properties

| Property | Bricks | Evidence |
|---|---|---|
| Multi-resource world | 1 + 31 | Brick 31: agents see sum; endpoints see per-resource |
| Meaningful resource geography | 17 + 20 + 31 | Brick 31: carbon-west/nitrogen-east enables real trade |
| Barrier routing | 1 + 32 | Brick 32: agent reaches (60.9, 55.3) around barrier |
| Full wall impenetrable | 1 + 32 | Brick 32: full wall blocks agent; ends x=47.5 |
| Terrain affects signal not consumption | 1 + 31 + 32 | Brick 32: sample=5.0 (terrain-modified), raw=10.0 |
| Seasonal resource cycling | 1 + 31 + 33 | Brick 33: 10→15→10→5 across quarter-periods |
| Regeneration one-way | 1 + 33 | Brick 33: 0.25 → 10.0; excess preserved |
| Moving source tracking | 1 + 33 | Brick 33: source (50,50)→(55,50); agent follows |
| Stochastic nutrient events | 1 + 33 | Brick 33: total 0 → 0.15 after stochastic=5.0 |
| Fire dual-effect | 1 + 31 + 32 + 34 | Brick 34: blocks perception AND consumes resources permanently |
| Spreading blight | 1 + 34 | Brick 34: radius 5 → 35 in 15 steps |
| Environmental damage | 8 + 13 + 22 + 34 | Brick 34: damage now emerges from the world |
| Single-parameter time control | 31–35 | Brick 35: `time_scale=2.0` doubles field.time per step |
| Simulation introspectability | 31–35 | Brick 35: `get_report()`, `snapshot()` |
| Environment complete | 31–35 | Brick 35: config covers all features in one object |
| Parameter sweeps | 31–35 | Brick 35: `sweep_config` with dotted paths |

### Cycle 7 (3D Extension) — 6 properties

| Property | Bricks | Evidence |
|---|---|---|
| 3D environment | 31–36 | Brick 36: trilinear sampling, spherical barriers, 3D hazards |
| Dimensional parameter | 35 + 36 | Brick 36: `WorldConfig3D(depth>0)` → dimensions=3 |
| 3D navigation | 36 + 37 | Brick 37: 3D agent reaches source at z=50 from z=20 |
| 2D-blind-to-3D-sources | 1 + 36 | Brick 37: 2D agent sees 0.0012 signal at z=0 |
| 3D barrier routing | 32 + 36 + 37 | Brick 37: agent routes around sphere, ends x=82.1 |
| 3D agent compatibility | 2 + 36 + 37 | Brick 37: ViabilityRegulator wraps; WorldControl3D drives |

**Total: ~65 emergent properties**, each backed by a specific falsifiable
test.

---

## File manifest

| # | File | Deps | Tests |
|---|---|---|---|
| 1 | `brick1_hyphal_agent.py` | — | 4 |
| 2 | `brick2_viability_regulator.py` | 1 | 7 |
| 3 | `brick3_structural_memory.py` | 1, 2 | 7 |
| 4 | `brick4_branching_controller.py` | 1, 2, 3 | 12 |
| 5 | `brick5_transport_layer.py` | 4 | 13 |
| 6 | `brick6_spitzenkoerper_emulator.py` | 5 | 8 |
| 7 | `brick7_assembly_baseline.py` | 1–6 | 9 |
| 8 | `brick8_damage_healing.py` | 7 | 9 |
| 9 | `brick9_network_scale_learning.py` | 7, 8 | 7 |
| 10 | `brick10_adaptive_transport.py` | 1–7 | 9 |
| 11 | `brick11_anastomosis.py` | 10 | 12 |
| 12 | `brick12_pruning_recycling.py` | 11 | 13 |
| 13 | `brick13_length_thickness_damage.py` | 5–12 | 15 |
| 14 | `brick14_endpoint_agent.py` | — | 17 |
| 15 | `brick15_signal_field.py` | 14 | 15 |
| 16 | `brick16_trust_and_cost.py` | 14, 15 | 15 |
| 17 | `brick17_resource_exchange.py` | 14 | 12 |
| 18 | `brick18_collective_response.py` | 14, 15, 17 | 13 |
| 19 | `brick19_multispecies_quorum.py` | 18 | 12 |
| 20 | `brick20_trust_gated_trade.py` | 16, 17 | 13 |
| 21 | `brick21_quorum_amplification.py` | 18, 19, 20 | 12 |
| 22 | `brick22_damage_quorum.py` | 11, 13, 15, 16, 18, 19, 21 | 11 |
| 23 | `brick23_equipotential_clusters.py` | — | 15 |
| 24 | `brick24_cluster_signal_attribution.py` | 14, 16, 23 | 15 |
| 25 | `brick25_cluster_trade.py` | 17, 20, 23, 24 | 14 |
| 26 | `brick26_cluster_quorum.py` | 19, 21, 23 | 9 |
| 27 | `brick27_spore_dispersal.py` | 1, 2, 3 | 16 |
| 28 | `brick28_cluster_spores.py` | 3, 23, 27 | 13 |
| 29 | `brick29_selection.py` | 1, 2, 3, 27 | 14 |
| 30 | `brick30_protocol_serialization.py` | 3, 14, 16, 27 | 15 |
| 31 | `brick31_multi_resource_field.py` | 1 | 16 |
| 32 | `brick32_terrain_field.py` | 1, 31 | 16 |
| 33 | `brick33_temporal_field.py` | 1, 32 | 19 |
| 34 | `brick34_hazard_field.py` | 1, 33 | 18 |
| 35 | `brick35_world_control.py` | 31–34 | 26 |
| 36 | `brick36_3d_support.py` | 31–35 | 15 |
| 37 | `brick37_agent_3d.py` | 1, 36 | 16 |

**Total: 482 tests.**

---

## Known limitations

Honest list of what the architecture does **not** do or where the
implementation has known gaps.  Ordered roughly by severity.

### Structural

1. **3D protocol layer doesn't exist.**  Bricks 14–30 (`PlantEndpoint`,
   `SignalField`, `TrustModel`, trade, quorum, clusters, spores) are
   **2D-only**.  A 3D agent on a 3D field works.  A 3D *endpoint* at
   `(50, 50, 50)` doesn't — endpoints have only `(x, y)` roots.
   Extending the protocol layer to 3D is a full future cycle.

2. **`StructuralMemory.directional_bias` is 5-element (2D).**  The 3D
   agent's 6-direction sensors aren't wired to `StructuralMemory`.
   Bricks 2, 3, 4 aren't 3D-aware.  So 3D agents can navigate but don't
   inherit the full architecture's memory/branching/viability stack.

3. **`ViabilityRegulator._snapshot` doesn't capture z.**  Minor: only
   affects history display, not behavior.  Brick 37's 3D agent can be
   wrapped by Brick 2, but `.history` records 2D positions.

### Cluster / cluster-related

4. **Cluster trade edge case.**  Only the last cluster member's
   endpoint is stored in `ledger.endpoints[cluster_id]`.  If multiple
   cluster members propose trades, only the last proposer is used for
   settlement.

5. **`ClusterAwareQuorumSensor`'s `partner_weights` uses `max` of
   member weights.**  Alternative mean would dilute trust of a single
   reliable member.  Max is more permissive; documented as a design
   choice.

6. **Cluster dissolution timing.**  If a cluster forms at step T and
   then dissolves at step T+k, `cluster_id()` changes mid-run.
   Downstream code that captures `cluster_id()` at time T will be
   stale by T+k.  Tests use fresh lookups.

### Environment / control

7. **No mid-simulation checkpointing.**  `WorldControl.snapshot()`
   captures config + metrics + step count, but **not** field grid state
   or RNG states.  Full save/restore would require serializing numpy
   grids, conductance dicts (frozenset keys), and RNG state.  Replay
   from config is the current workflow.

8. **No CLI runner.**  Each demo is a Python function.  A
   `mycelium.py run scenario.json` command would require building
   config parsing + agent setup + result reporting as a CLI tool.

9. **No 3D scenario templates.**  All scenarios in Brick 35 are 2D.
   Users construct `WorldConfig3D` manually.

10. **`WorldConfig3D` is a separate dataclass.**  `WorldConfig` doesn't
    have a `depth` field; users wanting 3D must use `WorldConfig3D`.
    `from_dict`/`to_dict` round-trip needs the right class.

11. **No 3D moving source in 2D fields.**  `TemporalField` (Brick 33)
    moves sources in `(x, y)`.  `TemporalField3D` adds `vz`.  A 2D
    field can't have a source moving in z.  (This is correct behavior;
    noted for completeness.)

12. **Seasonal regeneration interaction.**  `TemporalField` (Brick 33)
    doesn't currently support seasonal regeneration (baseline doesn't
    oscillate with season).  A `regeneration_baseline_seasonal` option
    is future work.

13. **Stochastic spatial correlation.**  Brick 33's stochastic events
    are uniformly distributed positions.  Real nutrient clusters
    spatially.  A "spatial correlated stochastic" option would add
    another dimension.

14. **Hazard-seasons interaction.**  Fire doesn't trigger more often
    in summer.  Hazards have explicit `start_time` per config; no
    correlation with seasons.  Users could script this via multiple
    scheduled hazards but not via a "seasonal fire rate" parameter.

### Propagation / evolution

15. **Consistent liar limitation.**  Brick 16's trust model trusts a
    *consistent* liar.  A sender that always emits 1.0 (regardless of
    whether it's telling the truth) has consistency 1.0 → trust 1.0.
    Brick 16 cannot distinguish consistent liar from honest sender.
    Brick 18's quorum detection is one partial remedy (multiple
    independent observers) but not a complete solution.

16. **`sweep_config` doesn't support list-element modification.**
    Dotted paths navigate dicts and attributes, but not list indices
    (e.g., `"hazards.0.radius"`).  Users wanting to modify specific
    list elements would need to modify config directly.

17. **No 3D `StructuralMemory`, no 3D spores.**  Brick 27's spores
    have 2D position.  A 3D spore (`(x, y, z)`) is not implemented.
    Germinating a 2D spore into a 3D field puts it at z=0.

### Protocol / trade

18. **`TradeLedger` batch operations.**  No "settle all pending"
    method.  Each trade is a separate `execute` call.

19. **`PricingLedger.rate_history` not pruned.**  Over long runs, dict
    grows unbounded.  `rate_history[proposer]` is a list that gets
    appended per trade.  No decay or eviction.

20. **Trust model not serializable as JSON directly.**  `trust_scores`
    keys are `(sender, channel)` tuples — JSON serialization requires
    string conversion.  Brick 30 handles this via `serialize_trust_scores`
    (returns dict copy) but the tuple keys need custom encoding.

### Test / integration

21. **Test files as scripts, not pytest.**  Each brick's `run_all_tests()`
    is a standalone function.  Running `pytest` on the files won't pick
    up tests unless refactored as pytest functions.  The `if __name__ ==
    "__main__": run_all_tests()` pattern means you run each file
    independently.

22. **Some tests import `_mini_substrate` from later bricks.**  E.g.,
    Brick 22 imports `_mini_substrate` from Brick 18 even though Brick
    22 conceptually extends Brick 13.  This creates an awkward
    dependency graph.  It works but is fragile if you reorder files.

23. **`PricingLedger` and `TradeLedger` settle individual endpoints**
    via `ledger.endpoints[id] = self` — but Brick 25 uses
    `ledger.endpoints[cluster_id] = self`.  If a caller uses both
    (mixes individual and cluster trade in same ledger), the ID spaces
    could collide.  In practice they don't (individual IDs vs "cluster_N"
    string keys), but it's not enforced.

---

## Roadmap

The architecture is complete at 37 bricks.  Further work would either
extend into new territory or close known gaps.

### Short-term

- **CLI runner** (`mycelium.py`): run scenarios from config files
- **Pytest integration**: refactor tests into pytest functions
- **Consolidated ARCHITECTURE.md**: this file (done)
- **Scenario library**: named scenarios exercising Bricks 1–35 end-to-end
- **Full-stack demo**: "colony grows in multi-resource field, spores
  disperse across barrier, child colony forms cluster, quorum fires in
  response to fire hazard" — one scenario exercising everything

### Medium-term

- **3D protocol layer** (Bricks 38–43): `StructuralMemory3D`,
  `ViabilityRegulator3D`, `PlantEndpoint3D`, `SignalField3D`,
  `EquipotentialSubstrate3D`, `Spore3D`.  Would complete the "fully
  works in 3D" story.
- **Persistence layer** (Brick 44): mid-simulation checkpointing
- **Trust evolution** (Brick 45): trust subject to selection in Brick 29;
  reputation becomes an evolved trait
- **Hybrid spores** (Brick 46): two spores combine for sexual-reproduction
  analog

### Long-term / speculative

- **Learned topology policy** (Bricks 47+): the CANOS-Switch paper's
  primary contribution — a policy that learns edge add/remove given an
  objective.  Would require a global objective for the substrate and a
  differentiable relaxation.  Substantial; changes substrate from
  emergent dynamics to learnable optimization.
- **Multi-colony fusion** (Brick 47): two colonies grown from different
  seeds meet and fuse (Fricker §4.5 — *Coniophora puteana* fusions).
- **Ecosystem simulation** (Brick 48): multiple species in one world
  with competition/cooperation.
- **Oscillatory transport** (Brick 49): the Fricker §4.5 phase-locking
  observations.  Speculative — the paper itself says "we do not know
  what significance to attribute to these oscillating phenomena."

---

## What the architecture answers

**Original question** (start of the project): *Can mycelial networks
inspire novel model architectures AND novel communication protocols?*

**Answer**: Yes — and they can be the same substrate, built from 37
composable, individually-validated bricks, with:

- **Two primary theoretical anchors** (Šekrst, Fricker) fully realized
- **A protocol arc** (CMN literature) that uses the substrate as a medium
- **A cluster extension** (Zgubič et al.) formalizing functional units
- **A spore/evolution cycle** (novel mechanism) enabling cross-colony
  inheritance
- **An environment cycle** giving the architecture a world to live in
- **3D support** completing the dimensional extension

**64+ emergent properties**, each backed by a specific falsifiable test.
**482 tests** across 37 bricks.  **7 complete cycles**, each answering
one question about the architecture.

The architecture is complete in both 2D and 3D, with a config-driven
control console for any scenario.  Every brick is independently testable
and composable into the whole.  Every emergent claim has a control that
fails when the mechanism is removed.

**37 bricks.  7 cycles.  482 tests.  64+ emergent properties.  5 primary
papers mapped to central claims.  One philosophy: composition, not
construction.**

The Lord of the Rings point, fully realized: the Ents speak slowly,
trade at higher prices when untrustworthy, need multiple Ents to agree
before waking, count as one voice per grove, pass both their wisdom
and their grudges to their children, and their children's children
evolve toward better versions of both — in a world with seasons,
terrain, hazards, and (optionally) 3D space.
