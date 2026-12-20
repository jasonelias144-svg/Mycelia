# Brick 36: 3D Field Support

**Wraps:** Bricks 31–35 (subclasses all field classes for 3D)
**Wrapped by:** Brick 37 (3D Agent) — *planned*
**File:** `brick36_3d_support.py`
**Status:** ✅ 15 tests passing

### Purpose

Extend the environment stack (Bricks 31–35) to support **3D worlds**.
Every field class gets a 3D subclass.  `WorldConfig` gains a `depth`
parameter.  `build_field_3d` dispatches on `dimensions`.

**Backward compatibility guarantee**: all 451 tests from Bricks 1–35
still pass.  All 2D methods keep their signatures.  3D extensions are
keyword-only `z=0.0` additions.

**Scope note**: Brick 36 delivers 3D **fields**.  A 3D *agent*
(`HyphalAgent3D`) is Brick 37.  2D agents work on 3D fields via the
z=0 slice.

### The interface pattern

Every 3D method uses **keyword-only `z=0.0`** as an additional
parameter:

```python
# 2D call works (backward compat)
field.sample(50, 50)           # → samples z=0 slice

# 3D call (explicit)
field.sample(50, 50, z=25)     # → samples at depth 25

field.consume(50, 50, 5.0)          # → 2D
field.consume(50, 50, 5.0, z=25)    # → 3D

field.add_gaussian(50, 50, 10, 15)           # → 2D (z=0)
field.add_gaussian(50, 50, 10, 15, z=25)     # → 3D
```

The same pattern applies to terrain(x, y, *, z=0.0),
add_barrier_region(cx, cy, radius, *, cz=None), etc.

Interface

```python
class NutrientField3D(NutrientField):
    def __init__(width, height, depth, resolution=1.0, initial=0.0)
    .sample(x, y, *, z=0.0)          # trilinear
    .consume(x, y, amount, *, z=0.0)
    .add_gaussian(cx, cy, amplitude, sigma, *, z=0.0)
    .total_nutrient()                 # sum over 3D grid
    .depth, .nz

class MultiResourceField3D(MultiResourceField):
    def __init__(width, height, depth, resolution=1.0,
                 resources=None, initial=0.0)
    .sample(x, y, resource=None, *, z=0.0)
    .sample_all(x, y, *, z=0.0)
    .consume(x, y, amount, resource=None, *, z=0.0)
    .add_gaussian(cx, cy, amplitude, sigma, resource=None, *, z=0.0)

class TerrainField3D(TerrainField):
    def __init__(width, height, depth, resolution=1.0,
                 resources=None, initial=0.0, initial_terrain=1.0)
    .terrain(x, y, *, z=0.0)
    .add_barrier_region(cx, cy, radius, *, cz=None)   # sphere or cylinder
    .add_terrain_region(cx, cy, radius, value, *, cz=None)
    .set_terrain(x, y, value, *, z=0.0)

class TemporalField3D(TerrainField3D):
    .add_moving_source(cx, cy, amplitude, sigma, vx, vy, resource,
                        *, cz=0.0, vz=0.0)
    .moving_source_position(source_id) → (cx, cy, cz)

class Hazard3D(Hazard):
    def __init__(id, kind, cx, cy, cz, radius, start_time, duration, **params)
    .covers(x, y, time, z=0.0)         # sphere check

class HazardField3D(TemporalField3D):
    .add_fire(cx, cy, radius, duration, start_time=None, damage_rate=0.02,
              *, cz=0.0)
    .add_flood(...)
    .add_drought(...)
    .add_blight(...)
    .hazards_at(x, y, z=0.0)
    .damage_agents(agents, dt=1.0)     # 3D position check

@dataclass
class WorldConfig3D(_BaseConfig):
    depth: float = 0.0
    # __post_init__: depth > 0 → dimensions = 3

def build_field_3d(config):
    # 2D config → base build_field (unchanged)
    # 3D config → HazardField3D

class WorldControl3D(_BaseControl):
    # Uses build_field_3d instead of parent's
```

Design decisions

Decision Rationale
Subclasses of 2D classes Inherit all method implementations; override only dimension-specific ones
z as keyword-only arg Backward compat (2D calls unchanged).  3D callers use z=25 explicitly
Trilinear interpolation Direct 3D analog of 2D bilinear.  8 corners, weights multiply
_fields replaced in 3D subclass init Parent's init creates 2D NutrientFields; subclass replaces with 3D
Spherical barriers (cz=None → cylinder) cz=None means "apply to all z" (2D projection).  cz=<float> means sphere
3D moving sources use cz, vz Additional keyword args.  Parent's add_moving_source unchanged
Hazard3D separate class Hazard.covers(x, y, time) has 3 args; Hazard3D.covers(x, y, time, z=0.0) has 4.  Separate class keeps signatures clean
_agent_position returns 3-tuple HazardField3D overrides to include z.  Handles both HyphalAgent (no z attr) and HyphalAgent3D (has z)
__post_init__ sets dimensions WorldConfig3D(depth=50) → dimensions=3 automatically
build_field_3d dispatches Same call site works for 2D and 3D configs.  Uses parent's build_field for 2D
WorldControl3D doesn't call super().__init__ Parent's init calls parent's build_field (2D only).  Override does full setup with 3D dispatch
reset() re-runs build_field_3d Consistent with parent's reset semantics

Validation

Test Proves
test_nutrient_3d_sampling 3D sample at z=50 = 10.0; at z=0 = 0.0
test_nutrient_3d_consume 3D consume reduces z=50 sample
test_nutrient_3d_total 3D total_nutrient > 0
test_multi_resource_3d Multi-resource 3D works
test_terrain_3d Sphere barrier at cz=50 blocks z=50, not z=0
test_temporal_3d_moving_source Source moves in 3D (vx, vz both)
test_hazard_3d_fire Fire sphere at cz=50, sample at z=50 = 0, z=0 > 5
test_hazard_3d_sphere_boundary Point at z=55 in radius 10 covered; z=65 outside
test_config_3d_infers_dimensions depth=50 → dimensions=3
test_build_field_3d Returns HazardField3D from config
test_control_3d_basic WorldControl3D step advances time
test_backward_compat_2d depth=0 → 2D field (HazardField not HazardField3D)
test_2d_agent_on_3d_field Key test: Brick 1 agent chemotaxes on 3D field via z=0
test_determinism Same setup → same result
test_interface_consistent All expected methods present

Composition hooks

Downstream: Brick 37 (HyphalAgent3D) will use 3D fields with 3D
position/heading/movement.

Upstream: NutrientField3D inherits NutrientField (Brick 1).
HazardField3D inherits HazardField → TemporalField → etc.  All
2D tests still pass.

Backward compatibility preserved:

· All 451 tests from Bricks 1–35 still pass
· 2D WorldConfig works unchanged
· 2D build_field works unchanged
· 2D WorldControl works unchanged
· 2D agents on 2D fields: unchanged
· 2D agents on 3D fields: work via z=0 slice

Experiments

1. 3D source at z=0 vs z=50: source at z=50 doesn't appear at z=0
   slice.  Agent must reach a "high" position to detect it.  3D
   changes what "nearby" means.
2. 3D barrier sphere: sphere at (50, 50, 50) radius 10 blocks
   paths through its volume, not across its z-projection.  3D
   barriers have shape.
3. Moving source in 3D: source moves in (x, z) plane.  A 2D agent
   at z=0 sees signal fade over time.  3D motion is invisible
   to 2D agents.
4. Hazard sphere: fire at cz=50 only burns at z=50.  Hazards
   are localized in 3D.
5. Config round-trip: WorldConfig3D(depth=50).to_json() →
   WorldConfig3D.from_json(...) → still 3D.  Verify serialization
   preserves depth.
6. Compare 2D and 3D signal ranges: source at (50, 50, 50) has
   Gaussian radius 15.  Its 2D projection (sum over z) has wider
   effective radius.  3D signal is localized.
7. 2D agent on 3D field with moving source: agent at z=0.  Source
   moves up in z (from z=0 to z=50).  Agent's signal fades.  Agent
   can't follow (2D only).  3D requires 3D agents to track 3D
   sources.
8. 3D agent would be needed for: sources at z>0, barriers above
   z=0, hazards at z>0, moving sources with vz.  Brick 37 delivers
   the 3D agent.
