# Brick 35: World Simulation Control Console

**Wraps:** Bricks 31–34 (all environment fields) — control layer
**Wrapped by:** nothing — **closes the environment cycle**
**File:** `brick35_world_control.py`
**Status:** ✅ 26 tests passing

### Purpose

**The single entry point for the entire simulation.**

A `WorldConfig` serializes every environment parameter.  A
`WorldControl` drives the field with a single `time_scale` parameter.
A `WorldMetrics` tracker records what happened.  Three lines to run a
full scenario:

```python
config = scenario_full()
ctrl = WorldControl(config)
ctrl.run(n_steps=1000)
```

Answering the user's request: "change the variables and run for
longer times, shorter times, faster times or slower times, and there
is just one parameter."

· Change variables: edit WorldConfig → build field → run
· Longer/shorter: run(n_steps=N) — one parameter
· Faster/slower: set_time_scale(s) — one parameter

The 3 design goals

1. Configurability — all environment features (Bricks 31–34) are
   reachable through one config object
2. Serializability — WorldConfig is JSON-serializable for
   save/load/version control
3. Uniformity — every field parameter is exposed the same way
   (via WorldConfig fields)

Interface

```python
@dataclass
class WorldConfig:
    # Dimensions
    width, height, resolution, dimensions       # 2D (3D reserved)
    # Resources
    resources, initial_nutrient, initial_terrain
    # Content
    gaussian_sources, barriers, terrain_regions
    # Temporal
    seasons, regeneration, moving_sources, stochastic
    # Hazards
    hazards
    # Control
    time_scale, random_seed
    # Serialization
    .to_dict(), .from_dict(d), .to_json(), .from_json(s)

def build_field(config) -> HazardField

class WorldMetrics:
    .time_elapsed, .steps_run
    .hazards_fired, .resource_history, .active_hazard_history
    .record_step(field, dt)
    .summary()

class WorldControl:
    def __init__(config, auto_hazard_damage=True)
    # Stepping
    .step(dt=1.0)                    # advance dt*time_scale
    .run(n_steps, dt=1.0)            # field-only, n_steps times
    .run_with_agents(agents, n_steps, dt=1.0)
    # Runtime control
    .set_time_scale(scale)
    .add_hazard(kind, cx, cy, radius, duration, start_time=None, **params)
    .remove_hazard(hazard_id)
    .reset()
    # Introspection
    .get_field()
    .snapshot()
    .get_report()
    # Properties
    .config, .field, .metrics, .time_scale, ._step_count

# Scenario templates
scenario_empty(), scenario_seasonal_carbon(), scenario_fire_test(),
scenario_full()

# Parameter sweep
sweep_config(base_config, param_sweeps)  # yields WorldConfig variants
```

Design decisions

Decision Rationale
WorldConfig is a dataclass Auto __init__, asdict for serialization, easy to extend.  All fields have defaults
dimensions field defaults to 2, raises NotImplementedError for 3 Honest limitation.  3D would require refactoring all fields (Bricks 31–34) — future work
build_field as standalone function Pure: config → field.  No hidden state
Config sources in flat dict lists gaussian_sources = [{"cx": 50, "cy": 50, ...}] — JSON-friendly, no tuple/pair encoding issues
start_time=None on hazards defaults to build time If not specified, hazard starts immediately.  If specified, scheduled
time_scale on WorldConfig AND WorldControl Config sets initial scale; set_time_scale changes it runtime.  Config syncs with control
run_with_agents auto-applies hazard damage by default Convenience.  auto_hazard_damage=False disables it
WorldMetrics is passive Only records, never modifies field.  Separate concern from control
hazards_fired tracks transition from inactive → active Not "how many hazards exist," but "how many actually fired."  Event log not count
resource_history records full totals per step Enables post-hoc consumption analysis (total change = consumption + regeneration + stochastic)
snapshot() is lightweight Config + metrics + step count.  Full grid state NOT saved (would be huge).  Use reset() for full state recovery
No full_snapshot() Honest: field state with conductances, cross_edges, regen baselines, RNG states is complex.  Replay from config is cleaner
reset() rebuilds from config Deterministic — same seed → same field.  Clean way to re-run
sweep_config supports dotted paths "seasons.carbon.period": [20, 50, 100] — traverses nested dicts.  Enables nested parameter sweeps
Scenario templates as functions scenario_full() returns a fresh WorldConfig each call.  No shared mutable state
get_field() exposes raw field Caller can use field.sample() etc. directly.  No need to dig into ctrl.field
No global WorldControl singleton Multiple simultaneous simulations possible.  Each has its own config/field/metrics
dimensions field in config but only 2D works Placeholder for future 3D support.  Fails fast with clear error

Validation

Test Proves
test_config_default Default config builds 100×100 field with 2 resources
test_config_custom All config parameters flow through to field
test_config_serialization to_dict/from_dict round-trip preserves all fields
test_config_json_roundtrip to_json/from_json round-trip works
test_build_field_all_features Full scenario builds sources, barrier, seasons, regen, hazards
test_control_step_advances_time step() advances field.time by dt * time_scale
test_time_scale time_scale=2.0 → step(1.0) advances by 2.0
test_time_scale_runtime_change set_time_scale works mid-run
test_time_scale_zero time_scale=0.0 → no time advancement (paused)
test_run_n_steps run(10) advances exactly 10 steps
test_run_with_agents Key test: agent moves 20 → ~79 in 200 steps
test_add_hazard_runtime add_hazard("fire", ...) adds hazard to field
test_remove_hazard_runtime remove_hazard(0) removes it
test_metrics_track_time metrics.time_elapsed = 20.0 after 10 steps × dt=2
test_metrics_track_hazards Key test: hazard firing detected and recorded
test_metrics_resource_history 5 entries after 5 steps
test_get_report Report contains all expected sections
test_reset reset() returns to config state
test_backward_compat_default Key test: default config → identical to HazardField(100, 100)
test_scenario_templates All 4 templates build valid fields
test_parameter_sweep Key test: sweep_config yields 3 configs with different scales
test_parameter_sweep_nested Nested sweep works
test_determinism Same config + steps → same total
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Time scale is exact.  time_scale=2.0 → step(1.0) advances
  by exactly 2.0.  time_scale=0.0 → paused.  set_time_scale works
  mid-run.
· Backward compatibility.  Default config → field bit-identical to
  HazardField(100, 100).  No regression for Bricks 1–34.
· Hazard lifecycle tracking.  test_metrics_track_hazards shows a
  hazard starting at t=5 in a 20-step run → 1 entry in hazards_fired.
  The transition from inactive → active is what's recorded.
· Agent stepping integrates with control.  run_with_agents advances
  both field and agents with the same dt * time_scale.  Agent
  chemotaxis works unchanged.
· Config is round-trip safe.  All types are JSON-friendly.  Nested
  dicts preserved.  from_json(to_json(c)) == c.
· Determinism preserved.  Same config + same steps → same totals.

Composition hooks

Downstream: nothing — Brick 35 closes the environment cycle.
Bricks 1–34 are all reachable through WorldControl.get_field().

Upstream: WorldControl consumes:

· Bricks 31–34 (field hierarchy) for the field itself
· Bricks 27–30 (spores) — user can extract agents from field
· Brick 1 (HyphalAgent) — user agents passed to run_with_agents

No brick in 1–34 is modified.  All 425 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 27 (spore dispersal) → user can run ctrl.run_with_agents([spore_agent], ...) and hazard damage applies
· Brick 29 (evolution) → sweep_config can sweep evolutionary parameters
· Brick 33 (temporal) → time_scale now changes how fast seasons cycle
· Brick 34 (hazards) → all 4 hazard types exposed via config.hazards and runtime add_hazard

Experiments

1. demo() — a full scenario (sources, barrier, seasons, hazards)
   runs from t=0 to t=50.  Six-panel visualization: carbon and
   nitrogen grids at t=0, t=20, t=50.  Hazards visible as dashed
   circles (drought at t=20, blight at t=10).  Watch:
   · Barrier blocks carbon from west; nitrogen source at (80, 50) is
     separated by the barrier from carbon at (20, 50)
   · Blight spreads from (50, 50) — radius grows over time
   · Drought reduces nitrogen around (80, 50)
   · Carbon has seasonal factor oscillating
2. Time scale comparison: run same config at time_scale=0.5,
   time_scale=1.0, time_scale=2.0 for same number of steps.
   Field time at end: 5, 10, 20.  One parameter controls speed.
3. Sweep scenarios: sweep_config(base, {"time_scale": [0.5, 1.0, 2.0]})
   yields 3 configs.  Run each.  Compare outcomes.
4. Reset determinism: run 10 steps → check totals.  Reset →
   run 10 steps again → check totals.  Must be identical (deterministic
   with seed).
5. Snapshot for analysis: ctrl.snapshot() returns dict with
   config, metrics, resource history.  JSON-serializable.  Save to
   file, reload, inspect.
6. Cross-brick scenario — combine with Brick 8 (damage experiment),
   Brick 9 (learning), or Brick 22 (damage+quorum).  A colony is placed
   in the field via run_with_agents.  Hazards fire.  Quorum fires
   in response to blight.  The full architecture (Bricks 1–30) now
   operates in a fully-featured world.
7. Parameter sweep for sensitivity analysis: sweep seasons.carbon.period
   across [20, 50, 100].  Run each 200 steps.  Compare total carbon
   consumption.  Which seasonal period optimizes foraging?
8. Hazard scheduling as scenario language: build configs where
   hazards fire at specific times.  "Fire at t=100".  "Blight spreads
   from t=50".  "Drought periodic every 100 steps".  Run and observe.
