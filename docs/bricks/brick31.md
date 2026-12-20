# Brick 31: Multi-Resource Field

**Wraps:** Brick 1 (NutrientField) — a new wrapper class, no modification
**Wrapped by:** nothing yet (Bricks 32–35 will build on it)
**File:** `brick31_multi_resource_field.py`
**Status:** ✅ 16 tests passing

### Purpose

A world with **multiple resource types**.  Agents (Bricks 1–13) still
see scalar nutrient (the sum) — backward compatible.  Endpoints
(Bricks 14–30) can sample per-resource quantities, enabling **meaningful
trade**, **allocation decisions**, and **species-specific foraging**.

### What this unlocks

Bricks 1–30 have been tested against scalar fields.  Trade (Brick 17)
was trading "units of the same thing" — which is functionally
meaningless.  Brick 31 gives each resource its own distribution:

- Carbon might be west, nitrogen east
- Different species prefer different resources
- Trade becomes *actually exchanging different things*

This is the **foundation for the environment cycle**.  Bricks 32–35
(terrain, temporal, hazards, ecology) all build on the assumption
that resources are typed.

### Theoretical basis

**CMN literature**: real mycorrhizal networks trade *carbon*,
*mineral nutrients* (nitrogen, phosphorus), *water*, and *defense
signals*.  The current scalar field can't represent this.

**Fricker et al.**: real mycelial systems grow in heterogeneous soil
where different resources have different spatial distributions.
Scalar models obscure this.

This brick has no single-paper anchor — it's engineering-driven.
But it's consistent with the motivating biological metaphor.

### Interface

```python
class MultiResourceField:
    def __init__(width, height, resolution=1.0,
                 resources=None, initial=0.0)
    # properties:
    .resources                    # list[str]
    .grid                         # read-only sum of all resources
    .width, .height, .resolution
    # sampling:
    .sample(x, y, resource=None)  # total or specific resource
    .sample_all(x, y)             # dict {resource: value}
    # consumption:
    .consume(x, y, amount, resource=None)  # proportional or specific
        # returns actual amount consumed
    # injection:
    .add_gaussian(cx, cy, amplitude, sigma, resource=None)
        # resource=None → adds to ALL resources
        # resource=name → adds to that resource
    .add_resource_gaussian(cx, cy, amplitude, sigma, resource)
    .add_noise(sigma, resource=None, seed=None)
    # queries:
    .total(resource=None)         # total resource across field
    .total_all()                  # dict {resource: total}
    .resource_grid(resource)      # mutable grid for that resource
    .resource_names()             # list of resource names
