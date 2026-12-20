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
