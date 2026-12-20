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
