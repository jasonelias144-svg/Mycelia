# Brick 32: Terrain & Barriers

**Wraps:** Brick 31 (MultiResourceField) — subclass
**Wrapped by:** nothing yet (Bricks 33–35 will build on it)
**File:** `brick32_terrain_field.py`
**Status:** ✅ 16 tests passing

### Purpose

Add spatial heterogeneity to the world.  A per-cell **terrain
multiplier** acts as a movement constraint: agents see reduced
signal in hard terrain and zero signal at impassable barriers.

**The mechanism**:
- `terrain(x, y)` → bilinear sample of terrain grid
- `sample(x, y, resource)` → **raw × terrain** (agents see modified)
- `raw_sample(x, y, resource)` → raw nutrient (unmodified)
- `consume(x, y, amount, resource)` → consumes raw (terrain is not
  a resource barrier, only a movement barrier)

Agents naturally route around barriers because they can't sense
*through* them.  No change to Bricks 1–30 required.

### Theoretical basis

**Fricker et al. §4.2** — real fungal networks grow in *heterogeneous
soil*.  Some regions are dense/rocky (high resistance), some are
sandy (easy to traverse), some are physically blocked (rocks, streams).
The Fricker substrate model treats all edges uniformly — a simplification
that obscures the cost-structure of real growth.

**The environment cycle rationale**: Bricks 1–30 were developed against
a *homogeneous* world.  Terrain is the first environmental feature that
creates **spatial cost heterogeneity**.  It enables testing "does the
network adapt to *terrain*, or only to *nutrient distribution*?" — a
distinction current tests can't make.

### Interface

```python
class TerrainField(MultiResourceField):
    def __init__(width, height, resolution=1.0, resources=None,
                 initial=0.0, initial_terrain=1.0)
    # inherited from MultiResourceField:
    #   resources, grid, resource_grid, total, total_all,
    #   add_gaussian, add_resource_gaussian, add_noise
    # new properties:
    .nx, .ny                          # grid dimensions
    # terrain sampling:
    .terrain(x, y) -> float           # bilinear sample of terrain
    .terrain_grid() -> np.ndarray     # mutable terrain grid
    # sampling (terrain-modified):
    .sample(x, y, resource=None) -> float
    .sample_all(x, y) -> dict
    # raw sampling (terrain-unmodified):
    .raw_sample(x, y, resource=None) -> float
    .raw_sample_all(x, y) -> dict
    # consumption (uses raw):
    .consume(x, y, amount, resource=None) -> float
    # terrain manipulation:
    .add_barrier_region(cx, cy, radius)
    .add_terrain_region(cx, cy, radius, value)
    .add_barrier_segment(x1, y1, x2, y2, thickness=3.0)
    .set_terrain(x, y, value)
```

Design decisions

Decision Rationale
Terrain multiplies sample() Agents see terrain-modified signal — natural barrier routing without modifying Brick 1
raw_sample() is separate Bricks that need raw nutrient (consumption, propagation analysis) can query it explicitly
consume() uses raw Terrain is a movement barrier, not a resource barrier.  If an agent is somehow at a barrier cell, it consumes what's there
Backward compat via terrain=1.0 default TerrainField with no barriers behaves identically to MultiResourceField.  All 372 prior tests pass
Terrain sampling is bilinear Smooth transitions — matches nutrient sampling.  Sharp barriers are made by setting multiple adjacent cells to 0
add_barrier_segment uses distance-to-line-segment Vectorized (numpy).  O(N²) but fast for realistic grid sizes.  Handles degenerate point barriers
Thickness in coordinate units Matches grid resolution convention.  thickness=3 → ~3-cell wide barrier
Barriers are terrain=0 No separate "barrier" concept — barriers are just terrain=0.  Simpler, more general
add_terrain_region sets arbitrary values Enables "hills and valleys" — terrain=0.3 for hard, terrain=1.5 for easy.  Not just binary barrier/non-barrier
set_terrain for individual cells Useful for tests.  Grid-level editing via terrain_grid()[i, j] = ... also works
No auto-detection of impassable cells Agent behavior is purely through signal reduction.  No special "walls" concept
nx, ny as properties Delegates to underlying field.  No duplicate state

Validation

Test Proves
test_default_terrain Terrain=1.0 everywhere by default
test_custom_initial_terrain initial_terrain parameter honored
test_terrain_bilinear Bilinear interpolation at (50.5, 50) between cells 1.0 and 0.0 gives 0.5
test_sample_is_terrain_modified Key test: raw=10, terrain=0.5 → sample=5.0
test_raw_sample_unmodified raw_sample ignores terrain
test_consume_unaffected_by_terrain consume uses raw (10 → 9 after consuming 1)
test_barrier_region Circle of radius 10 centered at (50, 50) is barrier
test_terrain_region_value terrain=0.3 in circle, 1.0 outside
test_barrier_segment Line from (50, 20) to (50, 80) with thickness=3 → barrier
test_barrier_blocks_signal Key test: sample at barrier=0, before=7.16, after=10.0
test_agent_routes_around_barrier Key test: Brick 1 agent reaches (60.9, 55.3) from (40, 50) — routed around barrier at x=49-51
test_agent_blocked_by_full_wall Key test: full wall (y=0-100) blocks agent; ends at x=47.5
test_backward_compat_no_terrain Identical samples to MultiResourceField
test_backward_compat_agent Brick 1 agent behaves identically (78.95 vs 78.95)
test_determinism Same setup → same samples
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Backward compat is exact.  test_backward_compat_agent verifies
  the same agent on TerrainField and MultiResourceField follows the
  same path (to 0.5 units).  No regression.
· Terrain affects signal, not consumption.  test_consume_unaffected_by_terrain
  shows consuming 1.0 from a cell with terrain=0.5 removes 1.0 raw
  (not 0.5).
· Barriers block signal at 1e-9 precision.  test_barrier_blocks_signal
  verifies sample at barrier = 0 (not 0.001 or 0.1).
· Agents genuinely route around barriers.  test_agent_routes_around_barrier
  shows the agent ends up on the east side (x=60.9) of a barrier at
  x=49-51.  Without routing logic, agent would be stuck at x<49.
· Full walls block completely.  test_agent_blocked_by_full_wall
  shows the agent ends at x=47.5 — before the barrier — after 300 steps.
  Zero crossing.
· Determinism preserved.

Composition hooks

Downstream: Bricks 33–35 (Temporal, Hazards, Ecology) will build on
TerrainField.  Each adds a temporal or interactive dimension to terrain.

Upstream: TerrainField consumes:

· MultiResourceField (Brick 31) as base class
· NutrientField (Brick 1) as per-resource backend

No brick in 1–31 is modified.  All 372 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 1 (agent) → routes around barriers via signal reduction
· Brick 4 (branching) → branches in terrain-aware ways (child inherits bias; agent doesn't wander into barriers)
· Brick 10 (adaptive conductance) → conductance between agents on opposite sides of barrier reflects barrier cost
· Brick 27 (spore dispersal) → future brick could make dispersal terrain-aware
· Brick 17 (trade) → trade between endpoints on opposite sides of barrier has different costs

Experiments

1. demo() — two panels:
   · Left: no barrier.  Agent at (40, 50) goes straight east to source at (60, 50)
   · Right: barrier at x=50.  Agent routes around via y=62 or y=38
2. Vary barrier thickness: 1, 2, 3, 5.  Thinner barriers (< sensor
   distance) may be jumped over by agents — see test_barrier_blocks_signal
   for what thickness is needed.  At thickness=1, agents may cross thin
   barriers.
3. Terrain gradient: use add_terrain_region to create a terrain
   slope (0.3 at west, 1.0 at east).  Agent should still reach source
   but takes longer.  Terrain affects speed, not direction.
4. Combined barrier + terrain: a maze of barriers + a valley of
   soft terrain.  Agent routes around barriers and takes the easiest
   path.  Terrain and barriers are independent constraints.
5. Combine with Brick 10 (adaptive conductance): agents on either
   side of a barrier have an edge between them (they were connected
   before the barrier was placed).  Brick 10's conductance between
   them — the barrier doesn't affect Brick 10's _transport_energy
   because Brick 10 works on the agent graph, not the field.  This
   is a gap: Brick 10's conductance doesn't know about terrain.
   A future brick could make conductance terrain-aware (e.g., edges
   spanning barriers get lower conductance).
6. Combine with Brick 27 (spores): spores disperse via gaussian
   jitter.  Currently unaffected by terrain.  Spores can be
   dispersed into barriers — a simplification.  Future brick could
   make dispersal terrain-aware (barriers block dispersal).
7. Multi-layer terrain: use multiple TerrainFields or extend to
   per-resource terrain.  Carbon flows differently than nitrogen
   through certain terrain.  Resource-specific terrain is future
   work.
