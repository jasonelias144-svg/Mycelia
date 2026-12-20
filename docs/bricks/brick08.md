# Brick 8: Damage & Healing

**Wraps:** Brick 7
**Wrapped by:** nothing (experimental layer)
**File:** `brick8_damage_healing.py`
**Status:** ✅ 9 tests passing

### Purpose

Test whether the six-brick architecture can *recover from wounds* — not as a newly-coded mechanism, but as an **emergent property** of how branching, transport, and memory interact.

Three damage patterns (`random`, `clustered`, `sector`), one healing loop with three metrics (`recovery_time`, `recovery_ratio`, `wound_repop`), and a frozen-branching control to isolate the branching contribution.

### Theoretical basis

Not one of Šekrst's four criteria directly — this brick tests whether the four-criterion *sufficiency* extends to wound response. The closest analog is the paper's emphasis on **resilience as a signature of genuine minimal cognition**: a fungus that couldn't recover from damage would be a collection of tips, not a colony. Brick 8 makes that falsifiable in our architecture.

The clean control is **`freeze_branching_at_damage=True`**: grow the colony with branching, then freeze `branch_prob=0` right before damage. Now the colony is identical to a healing-capable mycelium except it can't branch. Any difference in recovery is *attributable to branching*.

### Interface

```python
DamageExperiment(forager, field)
    .warm_up(steps, dt)
    .apply_damage(pattern, fraction, **geometry)
        # pattern: "random" | "clustered" | "sector"
        # geometry: center=(cx,cy) for clustered; angle=... for sector
    .heal(max_steps, target_population, tolerance)
        # returns recovery_time (int) or np.inf

run_damage_recovery(forager_factory, field_factory, seed,
                    warm_up_steps, recovery_steps,
                    damage_pattern, damage_fraction,
                    freeze_branching_at_damage,
                    return_snapshots)
    # returns dict with pre_pop, post_damage_pop, final_pop,
    # recovery_time, recovery_ratio, wound_repop, wound_radius,
    # snapshots (optional)
```

Design decisions

Decision Rationale
Experiment layer, not mechanic Brick 8 code manipulates agents' internals (integrity → 0, remove from list) — it adds no new dynamics. Same discipline as Brick 7.
Three patterns, not one Random tests graceful degradation; clustered tests routing-around-wound; sector tests directional damage. Different failure modes, different lessons.
Wound geometry from victim positions wound_center = victim centroid; wound_radius = max victim distance from center. Purely descriptive — no prior knowledge of damage algorithm.
wound_repop computed at recovery end Answers "did the colony regrow into the damaged region?" — distinguishes regrowth-around from regrowth-into.
freeze_branching_at_damage flag The cleanest control. Grow normally, then isolate the branching contribution. If frozen-branching recovers as well as full stack, branching is not doing work.
recovery_time = np.inf for non-recovery Standard metric for "never happened"; composes with numpy reductions (np.nanmean etc.).
snapshots opt-in Returning full position arrays on every run would balloon memory; only the demo needs them.
Damage takes from weakest-first? No — spatial pattern only Brick 7 already tested weakest-first. Brick 8 tests spatial patterns, which model different failure modes.
apply_damage returns victim positions Enables geometric verification in tests and wound-visualization in the demo.
All seeds paired Same seed across random, clustered, sector, frozen for apples-to-apples.

Validation

Test Proves
test_geometry_clustered Victim-to-center distance < survivor-to-center distance — victims are spatially contiguous
test_geometry_sector Victim mean angle ≈ target angle (0.0) — victims are angularly contiguous
test_full_stack_recovers Full stack heals from 30% random damage: recovery_time finite, ratio > 0.6
test_frozen_branching_cannot_recover Frozen branching: recovery_time = inf, final_pop ≤ post_damage_pop — branching is the recovery mechanism
test_100_percent_damage_kills Boundary: 100% damage is unrecoverable
test_wound_repopulation Clustered damage: > 20% of the wound zone is repopulated by the healed colony — routing-into-wound
test_determinism Same seed → identical recovery metrics
test_sweep_runs Sweep over damage fractions runs cleanly
test_interface_consistent DamageExperiment exposes warm_up, apply_damage, heal

Key architectural properties guaranteed by the tests:

· Branching is the recovery mechanism. test_frozen_branching_cannot_recover isolates it: same colony, same seed, same damage, one knob (branch_prob=0). Frozen cannot recover; unfrozen recovers. No other brick is implicated.
· Wound repopulation is real. The colony doesn't just regrow around the wound; it regrows into it. test_wound_repopulation measures this directly.
· Damage geometry is correct. Clustered and sector patterns are verified against spatial/angular distance — no accidental random-k behavior.

Emergent property documented for the first time:

Wound recovery — the six-brick architecture can regrow from damage that is fatal to any single-brick or single-agent variant. The mechanism is not coded anywhere; it arises from the interaction of branching (Brick 4), transport (Brick 5), and directional memory (Brick 3). No brick contains wound recovery; the composed system does.

Composition hooks

No further bricks wrap Brick 8 — it's a validation layer. But it consumes:

· Brick 7's MyceliumForager as its unit under test
· Brick 4's mycelium.agents list for direct manipulation
· Brick 3's directional_bias implicitly (surviving agents retain their memory, enabling recovery toward food)
· Brick 5's transport layer implicitly (feeds the wound-adjacent survivors)

Brick 9 (Network-Scale Learning) will use run_damage_recovery as a probe — does training on a task change recovery dynamics? If a trained colony recovers worse, that's a specificity-forgetting trade-off worth understanding.

Experiments

1. Sweep damage_fraction at fixed seed — the demo() produces recovery_ratio and recovery_time curves for all three patterns. Expected: random degrades gently; clustered degrades sharply (wound zone repop takes time); sector is intermediate.
2. Compare freeze_branching_at_damage=True/False — same seed, same damage. The frozen control collapses; the full stack recovers. This is the cleanest single test in Brick 8 and the sharpest empirical claim in the whole architecture.
3. Try damage_pattern="sector", angle=np.pi/2 (north sector) vs angle=-np.pi/2 (south sector). If the colony was growing preferentially toward a nearby rich patch, damage to that side should be worse than the opposite side. Directional asymmetry is a signature of memory-in-the-colony.
4. Vary warm_up_steps at fixed damage fraction — pre-damage maturity matters. A young colony (30 steps) may not survive 30% damage; a mature one (250 steps) survives and heals. This shows that recovery is not just about branching probability but about having enough structure to regrow from.
5. Try wound_radius > max victim distance — artificially larger wound zone. If repopulation drops, it tells us the colony regrows at the wound boundary rather than deep in the wound. Useful for understanding the mechanism.
6. Disable transport (forager.transport.diffusion_rate = 0.0) before damage. Compare recovery. If transport matters, survival of wound-adjacent agents degrades and recovery slows. This isolates Brick 5's contribution to healing.
