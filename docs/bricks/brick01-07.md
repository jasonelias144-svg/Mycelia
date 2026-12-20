📚 Documentation — Artificial Mycelial Network

This is the first pass. I'll set up the front matter and Bricks 1–6 in a template that will extend cleanly as new bricks arrive. Every future brick turn will come with a matching ## Brick N section, following the same template, so the doc can be concatenated into a single artifact at any time.

---

Recommended file structure

```
docs/
  README.md                      ← front matter (below)
  01_hyphal_agent.md             ← Brick 1
  02_viability_regulator.md      ← Brick 2
  03_structural_memory.md        ← Brick 3
  04_branching_controller.md     ← Brick 4
  05_transport_layer.md          ← Brick 5
  06_spitzenkoerper_emulator.md  ← Brick 6
  .._future_bricks.md            ← appended as new bricks land
  TEMPLATE.md                    ← canonical brick template
```

Single-file composition is just cat README.md 0*.md — every section starts with ##  or #  so headings compose cleanly.

---

Artificial Mycelial Network — Architecture Documentation

Version: 0.6 — Bricks 1–6 validated (51 tests); Brick 7 in progress
Runtime: Python ≥ 3.8, numpy, matplotlib
Primary reference: Šekrst, K. (2026). Fungal Memory and Minimal Cognition. Topics in Cognitive Science.

---

Abstract

A bottom-up, brick-by-brick artificial network architecture inspired by fungal mycelia. Each brick is a small, independently validated module that wraps the previous one. Composed, the six bricks implement the four minimal-cognition criteria Šekrst (2026) attributes to fungi — plus two emergent properties (decentralized regulation, committed anticipation) that no individual brick contains.

---

Guiding philosophy

Composition over construction. No brick introduces new mechanics. Each one wraps its predecessor and adds a single dimension of behavior — so if a composition misbehaves, exactly one brick is implicated. Brick 7's test_singleton_equivalence verifies this: a full-stack singleton is bit-for-bit identical to the Brick 3 stack.

Non-representational by design. Following Šekrst, no brick stores a map, a symbol, or a plan. Memory is a modification of the agent's response function (Brick 3), not a data structure standing in for the world.

Decentralization by construction. No brick has access to global state. Branching (Brick 4) is triggered by the parent's own internal state; transport (Brick 5) flows along local edges; persistence (Brick 6) is per-agent momentum. The emergent network behaviors are consequences, not designs.

---

Šekrst criteria → brick mapping

Criterion (Šekrst 2026) Brick(s) Mechanism
Feedback-guided regulation 2 Viability modulation of agent speed
Maintenance of internal viability conditions 2 Energy + integrity bands
Historical coupling (non-representational memory) 3 Directional bias; stress priming
Plasticity across time scales 3 + 4 Slow bias learning; branching epochs
(emergent) Decentralized network regulation 4 + 5 Population + tree-shaped transport
(emergent) Committed anticipation 6 Short-timescale heading momentum

---

Architecture overview

Each brick wraps the one below; Brick 4 introduces a population of the inner stack.

```
┌──────────────────────────────────────────────────────────┐
│  SpitzenkoerperEmulator  (Brick 6)   — persistence       │
│  ┌────────────────────────────────────────────────────┐  │
│  │  TransportLayer       (Brick 5)  — flow + signal   │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  Mycelium           (Brick 4)  — population  │  │  │
│  │  │  ┌────────────────────────────────────────┐  │  │  │
│  │  │  │  StructuralMemory (Brick 3)  × N       │  │  │  │
│  │  │  │  ┌──────────────────────────────────┐  │  │  │  │
│  │  │  │  │  ViabilityRegulator (Brick 2)    │  │  │  │  │
│  │  │  │  │  ┌────────────────────────────┐  │  │  │  │  │
│  │  │  │  │  │  HyphalAgent (Brick 1)     │  │  │  │  │  │
│  │  │  │  │  └────────────────────────────┘  │  │  │  │  │
│  │  │  │  └──────────────────────────────────┘  │  │  │  │
│  │  │  └────────────────────────────────────────┘  │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────┘
```

---

Glossary

Terms used consistently across brick sections.

Term Definition First defined
Essential variable A scalar the agent must keep in-band to survive (energy, integrity) Brick 2
Viability band The acceptable range of an essential variable Brick 2
Critical threshold The level below which the agent freezes (stops moving) Brick 2
Structural memory Non-representational memory that modulates the response function Brick 3
Directional bias Per-sensor-angle reinforcement that makes turning in some directions more likely Brick 3
Stress priming Scalar that shifts viability bands earlier after an encounter with stress Brick 3
Branch trigger Coincidence of surplus == True and strong non-straight directional bias Brick 4
Transgenerational memory Inheritance of bias and priming from parent to child Brick 4
Transport Energy flow along parent↔child edges Brick 5
Stress signal Non-material signal that raises a neighbour's stress_priming Brick 5
Momentum EMA of recent headings; the persistence mechanism Brick 6
Persistence strength The blend coefficient s scaling sensor signal vs. momentum Brick 6

---

Brick index

# Name File Status Tests
1 Hyphal Agent brick1_hyphal_agent.py ✅ validated 4
2 Viability Regulator brick2_viability_regulator.py ✅ validated 7
3 Structural Memory brick3_structural_memory.py ✅ validated 7
4 Branching Controller brick4_branching_controller.py ✅ validated 12
5 Transport Layer brick5_transport_layer.py ✅ validated 13
6 Spitzenkörper Emulator brick6_spitzenkoerper_emulator.py ✅ validated 8
7 Assembly & Baseline brick7_assembly_baseline.py ⏳ in progress (9 drafted)

---

Brick 1: Hyphal Agent

Wraps: nothing (innermost)
Wrapped by: Brick 2
File: brick1_hyphal_agent.py
Status: ✅ 4 tests passing

Purpose

The smallest autonomous foraging unit. A tip that senses a local nutrient field, turns toward the best-looking direction, moves, and consumes. No map, no plan, no shared state.

Theoretical basis

Šekrst's account of the hyphal tip as the minimal cognitive unit. Its cognition is entirely local: it responds only to nutrient concentration at a handful of forward offsets. That locality is what makes the emergent behavior in later bricks genuinely decentralized rather than secretly centralized.

Interface

```python
HyphalAgent(x, y, heading, speed, sensor_distance, sensor_angles,
            turn_rate, noise, consumption_rate)
    .sense_gradient(field) -> relative_angle
    .step(field, dt)       -> sensed_value      # consumed by Brick 2
    .trace                 -> list[(x, y)]      # consumed by Brick 4
```

NutrientField (also defined in this file) is the environment: sample(x, y) and consume(x, y, amount) are the only surface the agent sees.

Design decisions

Decision Rationale
Discrete sensor-angle gradient estimation Cheap, robust to noise; matches how real hyphal tips sense concentration gradients
Ties favour current heading Prevents pathological circling in uniform fields
step() returns sensed value Contract needed by Brick 2 for viability intake
sense_gradient is a bound method on the instance Replaceable by Bricks 3 and 6 to inject bias/momentum without modifying Brick 1
sensor_angles mutable, exposed Brick 4 needs to reindex bias by slot
Consumption is a field operation Enables DynamicField (Brick 7) to track harvested totals

Validation

Test Proves
test_uniform_field No unintended drift; agent goes where told
test_chemotaxis Climbs a Gaussian gradient from 20 to ~78 in 200 steps
test_consumption Field depletes along path
test_continuity No teleportation between steps

Composition hooks

· .step() return value → Brick 2 (intake)
· .trace list → Brick 4 (branch origin)
· .sense_gradient replaceable → Bricks 3, 6
· .sensor_angles reindexable → Brick 4

Experiments

· noise=0.0 gives a clean gradient ascent.
· turn_rate=0.05 causes oscillation around the gradient.
· sensor_distance=10 gives "far-sighted" behaviour — cuts corners.

---

Brick 2: Viability Regulator

Wraps: Brick 1
Wrapped by: Brick 3
File: brick2_viability_regulator.py
Status: ✅ 7 tests passing

Purpose

Give the agent essential variables — energy and integrity — each with a viability band. When either drifts out of band, modulate the agent's existing behavior (speed) to bring it back. Adds no new actuators; only re-tunes what is already there.

Theoretical basis

Ashby's essential variables and Šekrst's maintenance of internal viability conditions. The regulator is where feedback-guided regulation first appears — energy runs low, agent slows, energy recovers.

Interface

```python
ViabilityRegulator(agent, initial_energy, initial_integrity,
                   energy_band, integrity_band, critical_energy,
                   critical_integrity, metabolism_rate, intake_rate,
                   movement_cost, strain_rate, ..., repair_rate, ...)
    .step(field, dt)      -> sensed_value
    .energy, .integrity   -> floats
    .dead                 -> bool
    .surplus              -> bool              # energy above band
    .history              -> list[dict]        # consumed by Brick 3
```

Design decisions

Decision Rationale
Wrapper, not subclass Bricks can be composed and tested independently
_modulate_behavior() restores base params each step A healthy agent always snaps back to base speed — prevents parameter drift
Only speed is modulated One dimension; simple to test; physiologically motivated
stress_damage when energy < 0.2 Implements the starvation→damage→less-foraging feedback loop
repair_target = 0.7 (not 1.0) Repair stops short of full — matches "maintenance within viable band"
surplus flag exposed Brick 4's branch trigger
step() preserves Brick 1's return contract Downstream bricks see the same signal

Validation

Test Proves
test_modulation_inactive_when_healthy No-op when all essentials in band
test_energy_depletion_barren Starves → slows → stops in a barren field
test_energy_recovery_rich Recovers from starvation in a rich field
test_integrity_repair Repairs damage when fed
test_stress_damage Starvation causes structural loss even without movement
test_chemotaxis_still_works Regulation doesn't break Brick 1
test_death step() becomes a no-op once dead=True

Composition hooks

· .history (list of {x, y, energy, integrity, speed}) → Brick 3
· .surplus flag → Brick 4
· .energy, .integrity → Brick 5 (transport flow)
· agent.speed modulation is the mechanism Brick 6 will generalize to turn-rate

Experiments

· Tighten energy_band=(0.3, 0.7): more conservative behavior, earlier slowdowns.
· stress_damage=0.01: the starvation trap becomes catastrophic — this is what motivates Brick 4.
· low_energy_speed_factor=0.9: modulation is too weak — agent depletes and dies.

---

Brick 3: Structural Memory

Wraps: Brick 2
Wrapped by: Brick 4
File: brick3_structural_memory.py
Status: ✅ 7 tests passing

Purpose

Two memory mechanisms, both non-representational:

1. Directional bias — a per-sensor-angle array reinforced when turning that way increased sensed nutrient.
2. Stress priming — a scalar that accumulates on stress and shifts the viability band thresholds earlier on the next encounter.

Neither stores a map. The bias lives in the agent's own response function; the priming shifts Brick 2's own reference points.

Theoretical basis

Šekrst's historical coupling — "current behavior being structurally modulated by past environmental interactions" — and plasticity across time scales. The bias is fast (per step); priming is slow (per excursion).

Interface

```python
StructuralMemory(regulator, bias_gain, bias_max, bias_decay,
                 delta_threshold, priming_gain, priming_decay,
                 priming_band_shift, priming_critical_shift)
    .step(field, dt)         -> sensed_value
    .directional_bias        -> np.array matching sensor_angles
    .stress_priming          -> float in [0, 1]
    .regulator               -> the wrapped Brick 2
```

Design decisions

Decision Rationale
Bias indexed by the agent's own sensor slots Non-representational — history-of-action, not a map
Update rule uses Δ(sensed) not absolute sensed Rewards the effect of a turn, not its context — Hebbian for behavior
Bias decays every step (bias_decay=0.99) Adaptive forgetting; prevents brittle ruts
Sensing amplification, not action override Preserves Brick 1's contract; bias changes what looks best, not what can be done
Priming shifts band thresholds, not behavior directly Regulator still computes the response; priming re-tunes its reference
Priming accumulates on stress entry-edge only One event per excursion; avoids continuous inflation
_install_biased_sensing() replaces agent.sense_gradient in place Downstream bricks see the biased version transparently

Validation

Test Proves
test_no_bias_in_uniform_field No spurious bias without gradient
test_bias_grows_toward_source Bias concentrates on the side of the source
test_bias_decays_without_signal Forgetting is real
test_directional_regrowth Trained agent beats fresh agent in noisy field (~5.8 units ahead)
test_priming_accumulates Entry into stress raises priming
test_priming_shifts_slowdown High priming → agent conserves at a higher energy (0.38 vs 0.19)
test_chemotaxis_intact Bricks 1+2+3 still climbs a clean gradient

Composition hooks

· .directional_bias → Brick 4 (branch trigger)
· .stress_priming → Brick 4 (inherited), Brick 5 (modulated by stress signal), Brick 6 (persistence strength)
· .regulator → Brick 4 (parent energy cost)

Experiments

· bias_decay=1.0: agent never forgets — gets stuck when the source moves.
· bias_gain=0.2: fast, brittle learning — superstitious after a single lucky turn.
· priming_decay=0.99: priming evaporates in ~100 steps (short timescale).

---

Brick 4: Branching Controller

Wraps: a population of Brick 3 instances
Wrapped by: Brick 5
File: brick4_branching_controller.py
Status: ✅ 12 tests passing

Purpose

Promote the singleton agent to a mycelium — a population that forks. A parent branches iff:

```
surplus == True
AND max(bias[non-straight slots]) > bias_threshold
AND rand() < branch_prob
```

The child inherits bias (+ noise, + boost on the branch slot) and a fraction of the parent's stress priming. The parent pays energy.

Theoretical basis

Šekrst's morphological plasticity across time scales and transgenerational memory. Branching is where the network becomes a network — but every decision is local to the parent's own state.

Interface

```python
Mycelium(initial_mem, max_population, branch_prob, bias_threshold,
         allow_straight, parent_energy_cost, child_initial_energy,
         bias_mutation_std, bias_boost_on_branch, priming_inheritance)
    .step(field, dt)             -> None
    .agents                      -> list of live StructuralMemory
    .dead_agents                 -> list
    .tree                        -> dict[child_id -> parent_id]
    .branch_events               -> list[(parent_id, child_id, step)]
    .total_born                  -> int
```

Design decisions

Decision Rationale
Straight-ahead bias does not branch Persistence is elongation; branching is lateral
Equal parent_energy_cost and child_initial_energy (0.30) Conserves system energy — tunable
Bias inherited in place via slice assignment Keeps Brick 3's biased-sensing closure live (same array reference)
Branch slot gets +bias_boost_on_branch Positive feedback on branch direction
stress_priming inherited by fraction Parent stress → child caution
max_population hard cap Safety for experiments; models resource limits

Validation

Test Proves
test_no_branch_without_bias No bias → no branching even at high branch_prob
test_no_branch_without_surplus Strong bias + low energy → no branching
test_no_branch_straight Straight-ahead bias is elongation, not branching
test_branch_probability Branch rate tracks branch_prob (0.051 vs 0.05)
test_parent_pays_cost Parent loses exactly parent_energy_cost
test_child_inherits_bias Child bias = parent + boost (exact with mutation_std=0)
test_child_heading_biased Child heading = parent + branch-slot angle
test_transgenerational_priming Child priming = parent × priming_inheritance
test_population_grows_in_rich_field Rich field → many branches
test_population_stable_in_poor_field Poor field → no growth, no spurious branching
test_max_population_cap Population cap honoured
test_full_stack_still_chemotaxes Bricks 1–4 still climb

Composition hooks

· .tree → Brick 5 (edges)
· .agents list → Bricks 5, 6
· .dead_agents used for post-damage analysis (Brick 7)

Experiments

· allow_straight=True: network grows as beams, not forks.
· bias_boost_on_branch=0.5: superstitious branching, beam-like network.
· parent_energy_cost=0.0: free reproduction → population explosion then crash.

---

Brick 5: Transport Layer

Wraps: Brick 4
Wrapped by: Brick 6
File: brick5_transport_layer.py
Status: ✅ 13 tests passing

Purpose

Add a resource + signal protocol over Brick 4's parent↔child tree. The analogue of cytoplasmic streaming:

1. Energy diffusion — bidirectional per-edge flow proportional to the energy gap; per-edge cap; receiver-side loss.
2. Stress signalling — a stressed endpoint raises its neighbour's stress_priming.

Both are strictly local. No agent sees more than its own neighbours across the graph.

Theoretical basis

Real mycelia move resources through the hyphal network independent of where they were absorbed. Šekrst emphasizes this network-level regulation as part of what makes the colony a cognitive unit rather than a bag of tips.

Interface

```python
TransportLayer(mycelium, diffusion_rate, loss, max_per_step,
               enable_stress_signal, stress_signal_threshold,
               stress_signal_gain, stress_signal_decay)
    .step(field, dt)          -> None
    ._transport_energy()      -> None     # public for tests
    ._signal_stress()         -> None
    ._edges()                 -> iter[(parent_id, child_id)]
    # pass-throughs: .agents, .dead_agents, .tree, ...
```

Design decisions

Decision Rationale
Snapshot-then-apply for energy transfers Outcome independent of edge order; tests become deterministic
Bidirectional flow driven by gradient Real hyphae flow both ways; direction is decided per-edge by local pressure
Receiver pays loss (2%) Transport has a real cost — biologically realistic and stabilizing
Per-agent outflow cap prevents negatives No agent sends more than it has
Dead agents terminate the chain Real dead hyphae don't conduct
Stress signal separate from energy Different mechanism, different timescale
Signal must be continuously renewed No permanent alarm

Validation

Test Proves
test_no_edges_no_flow Singleton: no transfers
test_no_flow_equal_energies Equal energies → no flow
test_flow_follows_gradient Parent 0.9 → child 0.1 with symmetric transfer
test_flow_both_directions Chain A-B-C flows A→B→C
test_energy_conserved_up_to_loss Total drops only by loss × flow
test_max_per_step_cap Per-edge cap honoured
test_no_negative_energy Starving parent + many hungry children: nobody goes negative
test_convergence Chain of 2 converges to common level
test_dead_agent_breaks_chain Dead middle: no A→C flow
test_stress_signal_propagates Starved child raises parent priming
test_stress_signal_no_signal_when_healthy Healthy pair: no signal
test_child_rescued_by_parent Key test: isolated child dies; transported child survives at I=1.0
test_full_stack_still_chemotaxes Bricks 1–5 still climb

Composition hooks

· _compute_net_inflow-style data → Brick 6 (though Brick 6 recomputes it before transport runs)
· .tree, .agents → Brick 6
· Full pass-through surface (agents, dead, tree, history) → Brick 7's façade

Experiments

· enable_stress_signal=False: same structure, no colony-level conservatism.
· loss=0.0: exactly conserved energy.
· max_per_step=0.02: trickle transport — starving child can no longer be rescued.
· diffusion_rate=1.0: colony behaves like one giant bag of energy.

---

Brick 6: Spitzenkörper Emulator

Wraps: Brick 5
Wrapped by: nothing (completes the chain)
File: brick6_spitzenkoerper_emulator.py
Status: ✅ 8 tests passing

Purpose

Add short-timescale heading persistence — the tip commits to its current direction even when the local gradient gets noisy. Strength increases with (a) net energy inflow (a fed agent has reason to keep moving forward) and (b) stress_priming (a primed agent doesn't dither).

Theoretical basis

The Spitzenkörper is the vesicle cluster at the hyphal tip that maintains directional growth. It's the physical machinery of commitment — the tip's direction is a physical state, not a refreshed decision.

Interface

```python
SpitzenkoerperEmulator(transport, momentum_alpha, base_strength,
                       transport_gain, priming_gain, max_strength,
                       max_correction, inflow_normalization)
    .step(field, dt)               -> None
    .momentum                      -> dict[agent_id -> heading]
    ._modulated_sense(agent, orig, field) -> corrected_turn
    ._strength_for(agent)          -> float
    ._compute_net_inflow()         -> dict[agent_id -> net energy flow]
```

Design decisions

Decision Rationale
Blend formulation raw - s·deviation, not additive correction Blend scales sensor noise by (1−s); correction does not. Verified ~3× more effective at reducing heading variance in a noisy field
max_correction cap Limits how much momentum can override a real gradient signal
Momentum is a per-agent EMA of headings No global state; each agent's own history
Strength grows with max(0, net_inflow) Donors don't commit harder; recipients do
Strength grows with stress_priming Primed agents act with less hesitancy
_net_inflow computed before transport step The correction anticipates incoming energy
Dead-agent cleanup every step Keeps momentum and _originals bounded
Wraps sense_gradient (not adding an actuator) Consistent with Bricks 3, 4, 5

Validation

Test Proves
test_momentum_pulls_heading_back Forced turn decays back toward momentum heading
test_no_effect_first_step No momentum yet → no correction
test_max_correction_cap Correction clipped to max_correction
test_inflow_boosts_strength Fed child has higher strength than donor parent
test_priming_boosts_strength Primed agent has higher strength than unprimed
test_noisy_field_straighter_path Path efficiency +51% in noise (mean over 5 seeds)
test_still_turns_toward_gradient Persistence doesn't break chemotaxis
test_full_stack_still_rescues Bricks 1–6 still rescue a starving child

Composition hooks

None — this brick completes the chain. Brick 7 (façade) consumes the whole stack.

Experiments

· base_strength=0.0: straighter-path test fails the 1.15× threshold — proves emulator does real work.
· momentum_alpha=0.95: extreme commitment; agent lags a moving source.
· momentum_alpha=0.2: near-instantaneous tracking; emulator effectively off.
· transport_gain=0.0 and priming_gain=0.0: pure base persistence, isolates the two feedforward paths.

---

Composition summary

Bricks 1–6 have 51 passing tests in isolation and in pairwise composition. Every brick's test_full_stack_* test additionally verifies that the version N-1 chain is not broken by the addition of brick N.

```
Brick 1  HyphalAgent            → 4 tests
Brick 2  ViabilityRegulator     → 7 tests  (wraps 1)
Brick 3  StructuralMemory       → 7 tests  (wraps 2)
Brick 4  Mycelium               → 12 tests (holds population of 3)
Brick 5  TransportLayer         → 13 tests (wraps 4)
Brick 6  SpitzenkoerperEmulator → 8 tests  (wraps 5)
──────────────────────────────────────────
Total:                            51 tests
```

---

Roadmap

# Name Purpose Status
7 Assembly & Baseline One-call façade + benchmark suite vs. 3 chemotactic baselines ⏳ in progress
8 Damage & Healing Sweep damage_fraction; measure recovery time; compare clustered vs. random damage 📋 planned
9 Network-Scale Learning Does the colony learn? Sequential task training; emergent generalist vs. specialist 📋 planned

---

Canonical template for future bricks

The doc section for Brick N will always follow this skeleton, so composition is a simple concatenation:

```markdown
# Brick N: [Name]

**Wraps:** [Brick N-1]
**Wrapped by:** [Brick N+1 | nothing]
**File:** `brickN_[snake_name].py`
**Status:** [designed | in progress | ✅ X tests passing]

### Purpose
One paragraph: what this brick adds, in one or two sentences.

### Theoretical basis
Which Šekrst criterion (or other source) motivates it.

### Interface
```python
Class(args...)
    .method(args...) -> return
    .property
```

Design decisions

Decision Rationale

Validation

Test Proves

Composition hooks

What the next brick consumes from this one.

Experiments

Things to try.

```

**Composition rules.** When appending Brick N:
1. Add a row to the brick index table.
2. Add a line to the roadmap table.
3. Add a `## Brick N` section between `Brick N-1` and `Composition summary`.
4. Update the test count in `Composition summary`.
5. Extend the `Šekrst criteria → brick mapping` table if Brick N adds a criterion.
6. Extend the `Glossary` if Brick N introduces new terms.

Everything else (front matter, Bricks 1..N-1) stays untouched. The doc is a concatenation of independent sections.

---

This is the documentation baseline. Every future brick turn will now produce **two outputs**: the code and the Brick N doc section (in the template above). Brick 7's section will be appended next, with the benchmark suite's actual results quantified in its Validation table.

Shall I proceed with **Brick 7 + its documentation section** now?
