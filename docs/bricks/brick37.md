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
