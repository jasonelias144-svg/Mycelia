"""
brick31_multi_resource_field.py
===============================
Brick 31 of the artificial mycelial network architecture.

Multi-resource field: a wrapper around multiple NutrientFields
(one per resource type).  Agents from Bricks 1-13 see the total
nutrient (sum across resources) — backward compatible.  Endpoints
from Bricks 14-30 can sample per-resource quantities, enabling
meaningful trade and allocation decisions.

Mechanism:
  - MultiResourceField wraps a dict {resource_name: NutrientField}
  - sample(x, y) → total across all resources (backward compat)
  - sample(x, y, "carbon") → carbon only
  - consume(x, y, amount) → proportional consumption (backward compat)
  - consume(x, y, amount, "carbon") → carbon only
  - add_gaussian(..., resource="carbon") → add to specific resource
  - add_gaussian(...) → add to all resources equally (backward compat)

Design principle: an existing agent (Bricks 1-13) operating on
MultiResourceField should behave identically to operating on
NutrientField.  Multi-resource is opt-in for protocol-layer code.

Dependency: brick1 (NutrientField).
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import NutrientField


# ============================================================
# Brick 31: MultiResourceField
# ============================================================

class MultiResourceField:
    """A field with multiple resource types, each a NutrientField.

    Backward compatible with NutrientField's interface — `sample(x, y)`
    returns the total across all resources, `consume(x, y, amount)`
    consumes proportionally.  Resource-specific calls use the
    optional `resource` parameter.
    """

    def __init__(self, width, height, resolution=1.0, resources=None,
                 initial=0.0):
        self.width = width
        self.height = height
        self.resolution = resolution
        self.resources = (list(resources) if resources is not None
                          else ["carbon", "nitrogen"])
        self._fields = {
            r: NutrientField(width, height, resolution, initial=initial)
            for r in self.resources
        }

    # --------------------------------------------------------
    # Properties
    # --------------------------------------------------------
    @property
    def grid(self):
        """Sum of all resource grids.  Read-only computed property.
        For per-resource grids, use `resource_grid(name)`."""
        result = None
        for f in self._fields.values():
            if result is None:
                result = f.grid.copy()
            else:
                result = result + f.grid
        return result

    def resource_grid(self, resource):
        """Return the actual grid for a specific resource (mutable)."""
        return self._fields[resource].grid

    def resource_names(self):
        return list(self.resources)

    # --------------------------------------------------------
    # Sampling
    # --------------------------------------------------------
    def sample(self, x, y, resource=None):
        """Bilinear sample.  If resource is None, returns the sum
        across all resources.  Otherwise the named resource only."""
        if resource is None:
            return sum(f.sample(x, y) for f in self._fields.values())
        return self._fields[resource].sample(x, y)

    def sample_all(self, x, y):
        """Return dict {resource_name: value} at (x, y)."""
        return {r: f.sample(x, y) for r, f in self._fields.items()}

    # --------------------------------------------------------
    # Consumption
    # --------------------------------------------------------
    def consume(self, x, y, amount, resource=None):
        """Consume `amount`.  If resource is None, consumes
        proportionally from each resource.  Returns actual amount
        consumed (could be less than `amount` if field is depleted)."""
        if resource is None:
            total = self.sample(x, y)
            if total <= 0:
                return 0.0
            actual = 0.0
            for r, f in self._fields.items():
                share = f.sample(x, y) / total
                before = f.sample(x, y)
                f.consume(x, y, amount * share)
                after = f.sample(x, y)
                actual += (before - after)
            return actual
        else:
            f = self._fields[resource]
            before = f.sample(x, y)
            f.consume(x, y, amount)
            after = f.sample(x, y)
            return before - after

    # --------------------------------------------------------
    # Adding resources
    # --------------------------------------------------------
    def add_gaussian(self, cx, cy, amplitude, sigma, resource=None):
        """Add a gaussian source.  If resource is None, adds to ALL
        resources equally (so total becomes len(resources) * amplitude).
        If resource is specified, adds only to that resource."""
        if resource is None:
            for f in self._fields.values():
                f.add_gaussian(cx, cy, amplitude, sigma)
        else:
            self._fields[resource].add_gaussian(
                cx, cy, amplitude, sigma)

    def add_resource_gaussian(self, cx, cy, amplitude, sigma, resource):
        """Add gaussian to a specific resource (explicit form)."""
        self._fields[resource].add_gaussian(
            cx, cy, amplitude, sigma)

    # --------------------------------------------------------
    # Totals
    # --------------------------------------------------------
    def total(self, resource=None):
        """Total resource across the field (or per-resource)."""
        if resource is None:
            return sum(f.total_nutrient() for f in self._fields.values())
        return self._fields[resource].total_nutrient()

    def total_all(self):
        """Dict {resource: total}."""
        return {r: f.total_nutrient() for r, f in self._fields.items()}

    # --------------------------------------------------------
    # Noise injection (helper for tests / demos)
    # --------------------------------------------------------
    def add_noise(self, sigma, resource=None, seed=None):
        """Add gaussian noise to grid(s).  If resource is None,
        applies to all resources with independent noise.  Clips
        negatives to 0."""
        rng = np.random.RandomState(seed) if seed is not None else np.random
        if resource is None:
            for f in self._fields.values():
                f.grid += rng.normal(0, sigma, f.grid.shape)
                f.grid = np.clip(f.grid, 0.0, None)
        else:
            f = self._fields[resource]
            f.grid += rng.normal(0, sigma, f.grid.shape)
            f.grid = np.clip(f.grid, 0.0, None)
