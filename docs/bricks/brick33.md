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
