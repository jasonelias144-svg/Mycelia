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
