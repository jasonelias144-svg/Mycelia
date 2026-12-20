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
