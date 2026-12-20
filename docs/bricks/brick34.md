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
```

Design decisions

Decision Rationale
Hazards as perception mods, not movement blocks Preserves architecture invariant: agents pull from field.  Fire "starves" agents rather than "killing" them — via Brick 2's viability
Fire permanently consumes resources (grid=0) Burns are permanent.  Also updates _regen baseline so regeneration doesn't restore fire damage
Fire + Flood set terrain=0 in region (perceptual block) Reuses Brick 32's terrain-multiplies-sample pattern.  Agents naturally route around (their gradient sees 0 at barrier cells)
Drought multiplies sample by severity Cleaner than terrain=0 — allows partial perception.  Agents can still see droughted resources, just at reduced strength
Blight spreads via current_radius(time) No state mutation for spread — computed dynamically from start_time + spread_rate * elapsed.  Idempotent
Direct damage via damage_agents(agents, dt) Opt-in.  Doesn't couple field to agent type.  Control console or test can pass any agent list
damage_agents tries multiple integrity attribute patterns agent.regulator.integrity (StructuralMemory) → agent.integrity (raw).  Skips agents without integrity (PlantEndpoint has reserves, not integrity)
Hazards stack multiplicatively Fire + drought at same point → terrain=0 (fire), sample=0.  Two fires → terrain=0, damage summed.  Two droughts → severity multiplied
start_time=None defaults to current time Convenience.  add_fire(50, 50, 10, 20) starts fire now.  add_fire(..., start_time=100) schedules for later
remove_hazard(id) for programmatic removal Control console can stop hazards mid-life.  Not strictly needed (hazards expire) but useful
hazard_summary() for external inspection Returns list of dicts with all hazard state.  JSON-serializable.  Enables external tools
No persistence/save/load State is reconstructible from constructor args + step history.  No serialization needed at field level — Brick 35 can handle config persistence
_burn_region re-burns every step Idempotent (0→0 no change).  Ensures resources can't regrow via regeneration during fire.  Simple
damage_agents doesn't propagate to endpoints automatically Caller chooses what to damage.  Endpoints aren't in mycelium.agents — caller must pass endpoint list separately if desired
No implicit damage_agents call in step_time Separate concern.  step_time modifies field; damage_agents modifies agents.  Caller orchestrates

Validation

Test Proves
test_fire_blocks_perception Key test: sample 10.0 → 0.0 during fire
test_fire_consumes_resources_permanently Key test: raw 10.0 → 0.0 during fire, stays 0 after fire expires
test_fire_is_time_bounded Fire expires; terrain restored; outside-fire sample unaffected
test_flood_blocks_terrain Flood sets terrain=0, sample=0
test_flood_does_not_consume Flood preserves raw resources
test_flood_restores Sample returns to pre-flood value after expiry
test_drought_reduces_sample Key test: severity=0.3 → sample 10.0 → 3.0 (exact)
test_drought_does_not_consume Raw resources intact during drought
test_drought_restores Sample returns after expiry
test_blight_damages_agents Key test: agent in blight loses 0.1 integrity; outside unaffected
test_blight_spreads Key test: radius 5 → 35 in 15 steps; catches agent at distance 30
test_blight_expires No more damage after duration; integrity stops dropping
test_multiple_hazards_stack Fire + drought at same point: terrain=0 wins
test_hazards_at_query Correctly identifies active hazards per point
test_hazard_summary Full state dict returned for external inspection
test_no_hazards_backward_compat Identical to TemporalField when no hazards
test_determinism Same setup → same result
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Fire is dual-effect.  test_fire_blocks_perception shows sample=0
  during fire; test_fire_consumes_resources_permanently shows raw=0
  after fire.  Two different mechanisms — perception blocked and
  resources gone.
· Fire's terrain block ends but resources stay gone.
  test_fire_is_time_bounded verifies the difference.
· Flood is perception-only.  test_flood_does_not_consume shows
  resources survive; test_flood_restores shows perception restores.
· Drought is multiplicative.  test_drought_reduces_sample verifies
  exact severity math (0.3 × 10 = 3).
· Blight spreads and damages.  test_blight_spreads verifies
  radius growth; test_blight_damages_agents verifies damage
  application.  Combined they model a spreading hazard.
· Blight expires cleanly.  test_blight_expires shows the
  damage pipeline stops after duration.
· Backward compatible.  No hazards → identical to TemporalField.

Composition hooks

Downstream: Brick 35 (World Simulation Control Console) will
consume HazardField through its query API (hazard_summary(),
active_hazards(), hazards_at()) to enumerate and drive hazards
from a config.

Upstream: HazardField consumes:

· TemporalField (Brick 33) as base class — time, seasonal, regen, moving, stochastic
· TerrainField (Brick 32) — terrain state
· MultiResourceField (Brick 31) — per-resource fields
· NutrientField (Brick 1) — per-resource grid

No brick in 1–33 is modified.  All 407 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 8 (damage recovery) → damage is now environmentally
  triggered.  A colony facing fire has different recovery needs than
  one facing flood
· Brick 13 (edge damage) → hazards add another damage mechanism.
  Substrate damage from grazing vs. hazard damage from fire
· Brick 22 (damage + quorum) → quorum can now fire in response to
  environmental attacks, not just experimenter-imposed damage
· Brick 29 (selection) → fitness can include "survives fires" —
  natural selection under environmental pressure
· Brick 33 (temporal) → hazards are time-bounded.  A colony
  trained in a no-hazard world fails when the next generation faces
  fire.  Evolutionary pressure from hazards
· Brick 32 (terrain) → fire adds temporary terrain blocks.
  Terrain is not just "static geography" anymore — it moves

Experiments

1. demo() — 3 panels at t=0, 10, 25.  All 4 hazard types
   present (fire, flood, drought, blight).  Watch the sample
   landscape change: fire permanently consumes carbon around (20, 20);
   flood temporarily blocks (80, 80); drought reduces (50, 50);
   blight spreads from (40, 70).
2. Fire + agent: agent at (20, 20) in fire.  Advance time.
   Agent's sample drops to 0 → gradient sensing fails → agent wanders
   randomly.  If it wanders outside fire, it recovers.  If not, it
   starves.  Fire kills by starvation, not direct damage.
3. Blight + agent: agent at (20, 50) in blight.  damage_agents
   applied every step.  Agent integrity drops from 1.0 → 0.0 over
   10 steps (damage_rate=0.1).  Direct damage kills.
4. Blight spreading to catch agent: agent starts at (50, 50),
   blight at (20, 50) with spread_rate=2.0.  At t=0, not covered.
   At t=15, radius=35 → agent covered → damage starts.
   Blight is a spreading hazard that eventually reaches nearby agents.
5. Combined hazards: fire at (30, 30), flood at (70, 70), blight
   at (50, 50).  Watch agents route around fire/flood, avoid blight,
   forage in unaffected regions.  The world has zones of different
   danger levels.
6. Combine with Brick 29 (evolution): fitness = "survived 100
   steps with a fire at (50, 50) starting at t=20".  Selection
   favors spores whose children avoid the fire zone.  Hazards
   become evolutionary pressure.
7. Combine with Brick 30 (trust): a sender near a fire has its
   signals blocked (terrain=0 in fire).  Receiver's trust in that
   sender drops (signals don't arrive).  Fire damages trust
   relationships via signal disruption.
8. Seasonal fire: combine set_season (Brick 33) and add_fire
   (Brick 34).  Fire during winter (carbon low) is less impactful
   than fire during summer (carbon peak).  Hazard impact is
   season-dependent.
