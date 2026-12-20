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
```

Design decisions

Decision Rationale
Wrapper around NutrientFields, not subclass Each resource is its own NutrientField.  Reuses all Brick 1 physics without modification
Default resources = ["carbon", "nitrogen"] Matches Brick 17's canonical trade pair.  Other resources opt-in
sample(x, y) returns sum Backward compat: agents from Bricks 1–13 operate on MultiResourceField without code changes
sample(x, y, resource="carbon") returns specific New interface for protocol-layer code that cares about resource types
consume(x, y, amount) proportional Backward compat: agent consuming "nutrient" takes proportionally from each resource
consume(x, y, amount, resource="carbon") specific Endpoints can consume specific resources.  Returns actual consumed (unlike NutrientField's silent in-place)
add_gaussian default = all resources Backward compat: adding "nutrient" adds to all.  Specific resource requires explicit param
add_resource_gaussian as alias Explicit naming for clarity in tests
grid property is sum (read-only) Backward compat: field.grid still exists.  But field.grid[i, j] = 5 doesn't work — use resource_grid(r)[i, j] = 5
resource_grid(name) returns mutable Enables direct manipulation when needed (tests, noise injection)
total() returns sum; total(resource) returns specific Same convention as sample
total_all() returns dict Convenience for reporting
add_noise helper Common pattern from Brick 7 tests; centralized here
consume returns actual amount NutrientField consumes in-place without return.  MultiResourceField returns the amount actually consumed — useful for tracking
Negative clipping on add_noise Match existing NutrientField test patterns

Validation

Test Proves
test_default_resources Default = ["carbon", "nitrogen"]
test_custom_resources Custom resource lists work
test_sample_total_and_per_resource Total = sum; per-resource exact
test_sample_all Dict of all resources at (x, y)
test_consume_specific_resource Key test: consuming carbon leaves nitrogen untouched
test_consume_proportional Key test: proportional consumption (0.3 total → 0.1 C + 0.2 N)
test_add_gaussian_default_all Default add_gaussian adds to all resources
test_grid_property_is_sum grid is read-only sum of all resources
test_resource_grid_mutable resource_grid(name) returns mutable grid
test_backward_compat_with_nutrient_agent Key test: Brick 1 agent chemotaxes on MultiResourceField normally
test_totals total() and total_all() consistent
test_empty_field_depletion Consuming empty field returns 0
test_noise_per_resource add_noise(resource=...) affects only that resource
test_meaningful_trade_setup Key test: carbon west, nitrogen east — the setup for meaningful trade
test_determinism Same setup → same values
test_interface_consistent All expected methods present

Key architectural properties guaranteed by the tests:

· Backward compatible.  A Brick 1 agent operating on
  MultiResourceField behaves identically to on NutrientField.
  Verified by test_backward_compat_with_nutrient_agent — the agent
  reaches x=79.5 from x=20.
· Resource specificity is exact.  test_consume_specific_resource
  verifies consuming carbon leaves nitrogen at 1e-9 precision.
· Proportionality is exact.  test_consume_proportional checks
  the proportional math (0.3 total → 0.1 C + 0.2 N).
· Meaningful trade is now possible.  test_meaningful_trade_setup
  creates the west-carbon / east-nitrogen configuration that makes
  Brick 17's trade mechanism finally meaningful.

Composition hooks

Downstream: Bricks 32–35 (Terrain, Temporal, Hazards, Ecology)
will all build on MultiResourceField.  Each adds a new environmental
feature:

· Terrain: per-resource spatial variation in transport cost
· Temporal: per-resource regeneration/decay cycles
· Hazards: per-resource susceptibility to events
· Ecology: per-resource competitive pressure

Upstream: MultiResourceField consumes:

· NutrientField (Brick 1) as per-resource backend

No brick in 1–30 is modified.  All 356 prior tests still pass.

Cross-brick interactions now enabled:

· Brick 17 (trade) → trade becomes meaningful (different resources)
· Brick 14 (species preferences) → species can prefer different resources
· Brick 15 (signal channels) → signals can be resource-specific
· Brick 20 (pricing) → pricing might be resource-dependent
· Brick 25 (cluster trade) → clusters can have resource profiles

Experiments

1. demo() — two panels showing carbon (west-rich) and nitrogen
   (east-rich) distributions.  The trade setup for Bricks 17/20/25.
2. Carbon-north/south contrast: carbon at north, nitrogen at south.
   Endpoints at NE trade with endpoints at SW.  Resource geography
   drives trade geography.
3. Three-resource field: carbon, nitrogen, water.  Trade can be
   2-for-1 (2 carbon for 1 nitrogen).  More complex exchange.
4. Depletion asymmetry: consume carbon aggressively for 100 steps.
   Carbon depletes, nitrogen stays.  Resource depletion is
   resource-specific.
5. Trade benchmark: run Brick 17/20/25 trade scenarios on
   MultiResourceField.  Compare to scalar-field behavior — trade
   should be more meaningful, and prices reflect resource availability.
6. Combine with Brick 22 (damage): apply damage to MultiResourceField
   — presumably damages specific resources.  Future brick could add
   resource-specific hazard types.
7. Species preference alignment: tomato (prefers carbon) starts on
   carbon-rich west, bean (prefers nitrogen) starts on nitrogen-rich
   east.  Each forages locally.  Species distribution tracks resource
   distribution.
8. Multi-resource trust: trust_scores are keyed by (sender, channel).
   Channels can be resource-specific.  A sender that delivered good
   carbon might not be trusted for nitrogen.  Trust becomes
   resource-specific.
