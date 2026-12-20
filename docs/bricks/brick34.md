# Brick 34: Environmental Hazards

**Wraps:** Brick 33 (TemporalField) — subclass
**Wrapped by:** Brick 35 (World Simulation Control Console) — *planned*
**File:** `brick34_hazard_field.py`
**Status:** ✅ 18 tests passing

### Purpose

Add **spatially and temporally bounded hazards** to the world:

- **Fire**: blocks terrain, permanently consumes resources in region
- **Flood**: blocks terrain temporarily, resources intact
- **Drought**: reduces sample multiplier temporarily
- **Blight**: spreads over time, damages agent integrity

Each hazard has a `start_time` and `duration`.  Effects are
scoped to a `radius` (blight's radius grows over time via `spread_rate`).

### The design principle

**Hazards modify perception, not direct agent behavior.**  Fire and
flood set `terrain=0` in region — agents see no signal, so gradient
sensing fails.  Drought multiplies `sample` by `severity`.  Only
blight has direct damage via `damage_agents()`.

This preserves the architecture's invariant: agents pull from the
field, field doesn't push to agents.  A fire doesn't "reach out" to
kill agents — it removes their perception of resources, and they
starve naturally via Brick 2's viability regulation.

**Direct damage is opt-in.**  The `damage_agents(agents, dt)` method
is a convenience.  A caller (or the future control console) can
invoke it explicitly, or not.

### Prepared for Brick 35 (World Simulation Control Console)

**Brick 35 will be the unified control layer.**  Brick 34 is designed
to make that possible:

- **All hazard parameters are explicit constructor args** — no
  hidden defaults except documented ones
- **All state is queryable** — `hazards_at(x, y)`, `all_hazards()`,
  `active_hazards()`, `hazard_summary()`
- **No hidden global state** — every hazard is a `Hazard` object in
  `_hazards` list, inspectable and mutable
- **`damage_agents` accepts arbitrary agent lists** — a control
  console can pass any set of agents (substrate agents, endpoint
  agents, spore-born agents) for damage
- **`remove_hazard(id)`** — hazards can be removed programmatically
- **`hazard_summary()` returns full JSON-serializable state** —
  readable by external tools

Brick 35 will add:
- **A single config object** (`WorldConfig`) aggregating all
  environment parameters
- **`SimulationConfig`** wrapping resource types, terrain, seasonal
  cycles, regen rates, hazard schedules
- **Time scale** (global `dt_scale` multiplying all steps)
- **Dimensionality** (2D now, 3D future — the config would declare
  which; fields would be built 2D or 3D accordingly)
- **Scenario runners** — "run 500 steps with this config, return
  summary"

The environment fields (Bricks 31–34) will remain untouched —
Brick 35 is a **control layer**, not an architecture change.

### Interface

```python
class Hazard:
    def __init__(id, kind, cx, cy, radius, start_time, duration, **params)
    .id, .kind, .cx, .cy, .radius, .start_time, .duration, .params
    .end_time → float
    .is_active(time) → bool
    .current_radius(time) → float          # grows for blight
    .covers(x, y, time) → bool
    .damage_rate() → float

class HazardField(TemporalField):
    def __init__(width, height, resolution=1.0, resources=None,
                 initial=0.0, initial_terrain=1.0)
    # inherited from TemporalField / TerrainField / MultiResourceField:
    #   sample, sample_all, raw_sample, raw_sample_all, consume,
    #   terrain, terrain_grid, add_barrier_region, add_barrier_segment,
    #   add_terrain_region, set_terrain, step_time, set_season,
    #   enable_regeneration, add_moving_source, add_stochastic,
    #   add_gaussian, add_resource_gaussian, total, total_all, grid,
    #   resource_grid, resource_names, time, nx, ny
    # new:
    .add_fire(cx, cy, radius, duration, start_time=None, damage_rate=0.02)
    .add_flood(cx, cy, radius, duration, start_time=None, damage_rate=0.0)
    .add_drought(cx, cy, radius, duration, severity=0.5,
                 start_time=None, damage_rate=0.0)
    .add_blight(cx, cy, radius, duration, spread_rate=0.0,
                start_time=None, damage_rate=0.1)
    .remove_hazard(hazard_id)
    .step_time(dt=1.0)                     # advances time + applies hazards
    .damage_agents(agents, dt=1.0)         # direct damage to agent list
    # query:
    .hazards_at(x, y) → list[Hazard]
    .all_hazards() → list[Hazard]
    .active_hazards() → list[Hazard]
    .hazard_summary() → list[dict]         # JSON-serializable state
    # hazard factor queries:
    .hazard_terrain_factor(x, y) → float
    .hazard_sample_factor(x, y, resource=None) → float
