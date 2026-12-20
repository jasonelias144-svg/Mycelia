# Brick 33: Temporal Dynamics

**Wraps:** Brick 32 (TerrainField) — subclass
**Wrapped by:** nothing yet (Bricks 34–35 will build on it)
**File:** `brick33_temporal_field.py`
**Status:** ✅ 19 tests passing

### Purpose

Make the world **change over time**.  Four temporal mechanisms:

1. **Seasonal oscillation** — per-resource sample multiplier
   oscillating as `1 + amplitude * sin(2π*time/period + phase)`
2. **Regeneration** — consumed resource regrows toward baseline
   (one-way: only pulls up, never removes excess)
3. **Moving sources** — gaussian sources drift with velocity (vx, vy)
4. **Stochastic events** — random gaussian additions at `rate*dt` per step

**The design constraint**: temporal behavior is opt-in.  A `TemporalField`
with no modes enabled behaves *identically* to `TerrainField`.  All
388 tests of Bricks 1–32 still pass.

**`step_time(dt)` is separate from `agent.step()`** — tests can advance
the world independently of agent motion, giving precise control over
what agents experience.

### Theoretical basis

**The environment cycle rationale**: Bricks 1–32 model a *static* world.
Agents can solve static fields by pure gradient ascent — memory
(Brick 3) is nearly pointless when the world doesn't change.

**Fricker et al. §4.2**: real mycelia grow in *dynamic* environments
where resources come and go, substrate dries out and re-wets, and
sources drift.  The paper treats the environment as temporally active.

**Šekrst's memory criterion**: "historical coupling" (Brick 3) only
becomes meaningful when the world *changes*.  A static world makes
memory pure overhead.  Brick 33 makes memory load-bearing again.

### Interface

```python
class TemporalField(TerrainField):
    def __init__(width, height, resolution=1.0, resources=None,
                 initial=0.0, initial_terrain=1.0)
    # inherited from TerrainField: nx, ny, terrain, terrain_grid,
    #   sample, sample_all, raw_sample, raw_sample_all, consume,
    #   add_barrier_region, add_barrier_segment, add_terrain_region,
    #   set_terrain, add_gaussian, add_resource_gaussian, add_noise,
    #   total, total_all, grid, resource_grid, resource_names
    # new property:
    .time                              # current time
    # main step:
    .step_time(dt=1.0)                 # advance time, apply all effects
    # seasonal:
    .set_season(resource, period, amplitude, phase=0.0)
    .clear_season(resource)
    .seasonal_factor(resource) -> float
    # regeneration:
    .enable_regeneration(resource, rate=0.01, baseline_grid=None)
    .disable_regeneration(resource)
    # moving sources:
    .add_moving_source(cx, cy, amplitude, sigma, vx, vy, resource) -> id
    .moving_source_position(source_id) -> (cx, cy) or None
    # stochastic:
    .add_stochastic(resource, rate_per_unit_time, magnitude_std, seed=None)
    .clear_stochastic(resource)
    # sampling (terrain × seasonal):
    .sample(x, y, resource=None)
    .sample_all(x, y)
```

Design decisions

Decision Rationale
step_time(dt) separate from agent.step() Agents control when they move; the world controls when it changes.  Precise test control
time read-only property Temporal state tracked internally, not exposed as mutable field
Seasonal is a sample-time multiplier Like terrain — perception-only.  Grid state unchanged.  Agent sees less in "winter"
Seasonal formula: 1 + amplitude * sin(2π*time/period + phase) Standard sinusoidal.  At t=0, factor = 1 + amp*sin(phase).  At phase=0, factor = 1.0 at t=0
raw_sample excludes seasonal Consistent with Brick 32's raw_sample (terrain-unmodified).  Raw = grid state, unmodified by perception
Regeneration is one-way Grid moves toward baseline only if below it.  Excess from moving sources / stochastic events is preserved
alpha = min(1.0, rate * dt) Prevents overshoot.  At rate*dt >= 1, full restoration in one step
Regeneration baseline captured at enable time Captures current grid.  User must call enable_regeneration before consumption for it to work
Moving sources computed as grid += (new_gauss - old_gauss) Incremental — only the moving source's footprint changes.  Old gaussian removed, new gaussian added.  Clipped at 0
Stochastic is Poisson-like If rate * dt >= 1, applies floor(rate*dt) events.  Otherwise 1 event with probability rate*dt
Stochastic events are random positions Not centered on existing sources.  Models spontaneous resource appearance
seed parameter on add_stochastic Deterministic RNG.  Same seed → same events
No interaction between regeneration and moving sources Both modify grid independently.  User should choose one mode or test their combination carefully
Seasonal applies at sample(resource=None) sum Aggregate = sum over per-resource seasonal-adjusted samples.  Not one factor
Terrain × seasonal in sample() Both perception multipliers compose multiplicatively.  Consistent
No automatic step_time from agent.step() Caller decides.  Tests can advance agents without advancing world, and vice versa

Validation

Test Proves
test_default_static No modes → step_time has no effect (sample unchanged after 100 steps)
test_time_advances step_time increments time
test_seasonal_factor_formula Exact formula: t=0→1.0, t=period/4→1.5, t=period/2→1.0
test_seasonal_sample_oscillates Key test: sample 10 → 15 → 10 → 5 across quarter-periods
test_seasonal_period_returns Sample returns to initial value after full period
test_seasonal_multiple_resources Different periods for carbon vs nitrogen (C > N at t=5)
test_seasonal_does_not_affect_raw raw_sample stays at 10.0 during factor=1.5
test_regeneration_restores Key test: depleted 0.25 → restored 10.0 after 10 time units
test_regeneration_rate_controls_speed High rate (0.5) regrows faster than low rate (0.01)
test_regeneration_zero_rate rate=0 → no change
test_regeneration_oneway Excess above baseline preserved (15.31 unchanged)
test_moving_source_moves Position (50, 50) → (55, 50) after dt=10, vx=0.5
test_moving_source_sample_shifts Key test: sample at old pos decreases, new pos increases
test_stochastic_adds_events Total carbon increases after stochastic event
test_stochastic_deterministic Same seed → same total
test_backward_compat_terrain Samples identical to TerrainField at 4 test points
test_backward_compat_agent Brick 1 agent ends at 78.95 on both fields
test_determinism Same setup → same result
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Seasonal oscillation is exact.  test_seasonal_sample_oscillates
  verifies samples 10.0 → 15.0 → 10.0 → 5.0 across quarter-periods.
  The formula 1 + amp*sin(2π*t/period + phase) is exact.
· Regeneration is one-way.  test_regeneration_oneway shows
  excess above baseline is preserved — regeneration only pulls up.
· Moving sources are incremental.  test_moving_source_sample_shifts
  shows old position drops from 10.0 → 8.8 and new position rises
  8.8 → 10.0.  Source genuinely moved.
· Backward compat is exact.  test_backward_compat_agent verifies
  the same agent follows the same path on TemporalField and TerrainField
  (to 0.5 units).
· Determinism preserved across all modes (with seed for stochastic).

Composition hooks

Downstream: Bricks 34 (Environmental Hazards) and 35 (Ecological
Pressure) will build on TemporalField.  Hazards can be time-limited
spans (fire that burns for 10 steps).  Competition can intensify
seasonally.

Upstream: TemporalField consumes:

· TerrainField (Brick 32) as base class
· MultiResourceField (Brick 31)
· NutrientField (Brick 1) as per-resource backend

No brick in 1–32 is modified.  All 388 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 3 (memory) → memory becomes meaningful.  Agents that
  remember "carbon was here at t=0" can find it again at t=50 when
  the season returns
· Brick 9 (learning) → learning becomes meaningful.  Persistent
  colony across trials now faces a changing world
· Brick 27 (spore dormancy) → dormancy becomes strategic.  Spores
  can wait through winter for spring germination
· Brick 30 (trust decay) → trust and time now compose.  A trust
  score inherited at t=0 decays by the time child germinates at t=100
· Brick 29 (selection) → selection across generations can
  optimize for seasonal fitness (performance during carbon-peak vs
  carbon-trough)

Experiments

1. demo() — two panels:
   · Left: seasonal oscillation of carbon (period 50) and nitrogen
     (period 100).  Two curves over 200 time units.
   · Right: moving source tracked by agent.  Source moves right at
     0.2/step.  Agent speed 0.5, noise 0.05.  Agent follows, ends
     within ~5 units of source
2. Vary seasonal amplitude: 0.1, 0.5, 1.0, 1.5.  At amp=1.0,
   factor oscillates from 0 to 2.  At amp=1.5, factor goes negative
   (agent moves away).  Amplitude controls seasonal severity.
3. Vary seasonal period: 10, 50, 200.  Short period = rapid
   oscillation, agent can't keep up.  Long period = slow, agent
   adapts.  Period controls how fast the world changes vs
   agent response time.
4. Regeneration rate sweep: 0.001, 0.01, 0.1, 1.0.  At rate=1.0,
   grid fully restores in 1 step.  At rate=0.001, takes 1000 steps.
   Rate controls recovery speed.
5. Moving source + agent: agent tracks moving source.  Agent
   speed 0.5 vs source speed 0.2 → agent keeps up.  Agent speed 0.1
   vs source speed 0.2 → agent falls behind.  Critical speed
   threshold.  Agent's directional_bias doesn't matter here —
   gradient sensing works, but speed limits tracking.
6. Seasonal + regeneration: carbon regenerates seasonally — in
   summer (factor 1.5), target is 1.5× baseline; in winter (factor
   0.5), target is 0.5× baseline.  Combine set_season and
   enable_regeneration with a seasonal baseline.  Not currently
   supported — would require modifying regeneration to compute
   seasonal target.  Future brick candidate.
7. Stochastic + spatial: 5 stochastic events at rate 5/unit_time
   over 100 steps → ~500 events.  Distribution across grid is uniform.
   Stochastic events model "nutrient appears randomly" — but
   correlated events (spatial clustering) aren't modeled.  Future
   brick could add spatial correlation.
8. Combine with Brick 27 (spores): spore germinates at t=0 with
   inherited bias.  Carbon is seasonal.  Child germinates into a
   world where carbon is currently depleted.  Child's inherited bias
   points toward where carbon was — but it's gone.  Inherited
   memory is now actively misleading.  Agent has to unlearn.
9. Combine with Brick 29 (evolution): fitness function is
   time-averaged sample at source.  Selection favors spores whose
   children reach high-carbon peaks consistently.  Selection
   pressure for seasonal adaptation.
10. Combine with Brick 30 (trust): trust inherited at t=0.
    Trust decays via TrustModel.step() — but TemporalField doesn't
    automatically step TrustModel.  Child's trust at t=100 (post-
    dormancy) is still whatever was inherited.  Trust is frozen
    during dormancy (consistent with Brick 30's design).  Only
    TrustModel.step() calls decay it.
