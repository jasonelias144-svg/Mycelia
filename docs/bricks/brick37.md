# Brick 37: 3D Agent

**Wraps:** Brick 1 (analog of HyphalAgent, but 3D)
**Wrapped by:** nothing (closes the 3D extension cycle)
**File:** `brick37_agent_3d.py`
**Status:** ✅ 16 tests passing

### Purpose

Deliver the **3D agent** that makes 3D worlds navigable.  Combined
with Brick 36 (3D fields), `dimensions=3` is now fully functional.

A `HyphalAgent3D` has:
- Position `(x, y, z)`
- Heading as **3D unit vector**
- 6 cardinal **sensor directions** (±x, ±y, ±z) by default
- Trilinear `sample` / `consume` at its full position
- 3D **movement** (heading-blended)
- Full compatibility with **WorldControl3D.run_with_agents**

### Interface

```python
class HyphalAgent3D:
    def __init__(x, y, z, heading=None, speed=0.5,
                 sensor_distance=2.0, sensor_directions=None,
                 turn_rate=0.3, noise=0.1, consumption_rate=0.01)
    # attributes:
    .x, .y, .z
    .heading                        # np.ndarray shape (3,), unit
    .speed, .sensor_distance, .sensor_directions, .turn_rate
    .noise, .consumption_rate
    .trace                          # list[(x, y, z)]
    # methods:
    .sense_gradient(field) -> np.ndarray  # best sensor direction
    .step(field, dt=1.0) -> float         # sensed value
    .position() -> (x, y, z)
```

Design decisions

Decision Rationale
Standalone class, not subclass of HyphalAgent Brick 1's HyphalAgent has heading as angle (radians) and 2D position.  Subclassing would require overriding most of the class.  Standalone is cleaner
Heading as 3D unit vector Simplest 3D orientation representation.  No azimuth/elevation math.  Normalized on set
6 cardinal sensors by default Simple, symmetric, familiar (hot/cold game).  Users can pass custom sensor_directions for spherical patterns
sense_gradient returns direction (not relative angle) 3D relative angles are awkward.  Return the direction the agent should turn toward.  Consistent naming with Brick 1 but different semantics — documented
Blend-based turning heading = normalize((1 - turn_rate) * heading + turn_rate * target).  Smooth turns.  Same idea as Brick 1's clip(da, -turn_rate, +turn_rate) but in 3D
Noise applied to heading vector, then re-normalized Prevents heading from drifting non-unit length
hasattr(field, 'depth') detects 3D field Clean 2D/3D field discrimination without trying/except
_sample_at / _consume_at helpers Encapsulate the 2D-vs-3D field branching.  Used by sense_gradient and step
sensor_distance=2.0 Same default as Brick 1.  Local sensing
consumption_rate=0.01 Same default as Brick 1
trace records (x, y, z) tuples Compatible with Brick 1's trace format, just 3-tuples instead of 2-tuples
.position() convenience method Returns 3-tuple.  Useful for tests and cross-brick code
No ViabilityRegulator wrapping Like Brick 1, standalone.  User can wrap in ViabilityRegulator (Brick 2).  Verified by test_3d_agent_with_viability_regulator
No boundary clamping field.sample clips internally.  Agent can go out of grid, sees boundary values.  Same as Brick 1
Compatible with WorldControl3D.run_with_agents No changes to Brick 36 needed.  _agent_position already handles 3D agents via getattr(agent, 'z', 0.0)

Validation

Test Proves
test_agent_basic_position Position (10, 20, 30) preserved
test_agent_heading_normalized Non-unit heading gets normalized
test_agent_moves_in_3d After 50 steps, agent has moved in x and z
test_agent_reaches_3d_source Key test: agent reaches (50, 50, 50) from (20, 50, 20) in 400 steps.  z > 40
test_agent_does_not_reach_source_below Agent descends from z=80 to z=20
test_2d_agent_cannot_detect_z_source Key test: 2D Brick 1 agent on 3D field sees ~0.0012 signal (vs 10.0 peak).  z=50 source invisible
test_agent_senses_3d_gradient sense_gradient returns ~[0, 0, 1] when source above
test_agent_senses_negative_directions sense_gradient returns ~[-1, 0, 0] when source west
test_agent_tracks_moving_3d_source Agent follows source moving in x and z
test_agent_respects_3d_barrier Key test: agent routes around sphere barrier at (50, 50, 50).  Ends at x=82.1
test_3d_agent_with_viability_regulator ViabilityRegulator (Brick 2) wraps 3D agent.  Energy drops, agent moves
test_3d_agent_with_world_control Key test: WorldControl3D.run_with_agents([a], 200) moves agent to z>30
test_2d_agent_still_works_on_3d_field Brick 1 agent operates on Brick 36 3D field at z=0 slice
test_agent_noise_direction Heading stays unit-length through noise
test_determinism Same seed → same position
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· 3D navigation works.  test_agent_reaches_3d_source shows
  agent travels from z=20 to z=50 (30 units) and reaches within
  10 units of the 3D source.
· 2D agents are blind to 3D sources.  test_2d_agent_cannot_detect_z_source
  shows 0.0012 signal at z=0 slice (vs 10.0 peak at z=50).
  The gap is real — 2D agents need Brick 37 to reach 3D sources.
· Barrier routing works in 3D.  Sphere barrier at (50, 50, 50)
  blocks direct path — agent routes around, ends at x=82.1
  (east of barrier).
· ViabilityRegulator works unchanged.  Brick 2 wraps 3D agent
  with no modification.  Energy drops, agent moves.
· WorldControl3D integration works.  run_with_agents moves
  3D agent through WorldControl3D with no code changes to
  Brick 36.
· 2D agents still work.  test_2d_agent_still_works_on_3d_field
  shows Brick 1 agent on 3D field at z=0 slice.  Full backward
  compat.
· Determinism preserved.

Composition hooks

Downstream: nothing — closes the 3D extension cycle.

Upstream: HyphalAgent3D consumes:

· 3D fields from Brick 36 (NutrientField3D, MultiResourceField3D,
  TerrainField3D, TemporalField3D, HazardField3D)
· 2D fields from Brick 1 (via z=0 slice)
· ViabilityRegulator (Brick 2) can wrap it
· WorldControl3D (Brick 36) can drive it via run_with_agents

No brick in 1–36 is modified.  All 466 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 2 (viability) → wraps 3D agent, energy regulation applies
· Brick 3 (memory) → StructuralMemory (Brick 3) will work with
  3D agent (its directional_bias is 5-element for 2D; 3D version
  would need different shape — future extension)
· Brick 8 (damage) → 3D agents take damage from Brick 34 hazards
  via damage_agents.  Verified by _agent_position in Brick 36
  handling .z
· Brick 36 (WorldControl3D) → 3D agent integrates natively
· Brick 34 (hazards) → 3D agent in a fire sphere at z=50 gets
  blocked (terrain=0) at z=50; outside sphere sees full signal

Experiments

1. demo() — 2 panels.  Left: 3D agent reaches source at
   (50, 50, 50).  Right: 2D agent on same 3D field, stuck at z=0.
   The visual contrast is the emergent property.
2. Start agent above source: agent at z=80, source at z=20.
   Agent descends.  Verify gradient sensing works in all 6 cardinal
   directions (not just +x, +z).
3. Start agent heading away from source: heading [-1, 0, 0],
   source east.  Agent must turn around (180°) via turn_rate.
   Verify smooth turning.
4. 3D barrier routing: sphere at (50, 50, 50), radius 15.
   Agent starts west (20, 50, 50), source east (80, 50, 50).
   Agent must route around the sphere (in x-y or x-z plane).
   Time to reach indicates 3D routing efficiency.
5. Combine with Brick 34 (hazards): fire sphere at (50, 50, 50).
   3D agent stops sensing signal — fire blocks terrain.  Agent must
   route around.  3D agent respects 3D hazards.
6. Multi-agent 3D scenario: 5 3D agents at different positions
   in a 3D world.  All navigate toward same source.  Multiple
   agents operate in 3D independently.
7. 3D + ViabilityRegulator + hazard: agent in fire region with
   viability regulation.  Fire blocks perception → agent starves via
   regulator's metabolism.  Natural interaction between Bricks
   2, 34, 37.
8. 3D agent on 2D field: verify degenerate case.  Agent should
   behave like 2D agent (z=0 slice).  Backward compat verification.
