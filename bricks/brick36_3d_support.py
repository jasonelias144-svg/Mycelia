"""
brick36_3d_support.py
=====================
Brick 36 of the artificial mycelial network architecture.

3D support for the environment stack (Bricks 31-35).

  - NutrientField3D       — 3D grid, trilinear sampling, 3D consumption
  - MultiResourceField3D  — 3D multi-resource
  - TerrainField3D        — 3D terrain, sphere/cylinder barriers
  - TemporalField3D       — 3D moving sources with vz
  - Hazard3D              — 3D hazard (sphere shape)
  - HazardField3D         — 3D hazards
  - WorldConfig3D         — config extension with depth
  - build_field_3d        — dispatches on dimensions
  - WorldControl3D        — control for 3D worlds

Design: 3D subclasses use keyword-only z=0.0 for full backward
compatibility.  sample(x, y) works (samples z=0 slice).
sample(x, y, z=25) samples at depth 25.

Dependency: brick1, brick31-35.
"""

import numpy as np
from dataclasses import dataclass

from brick1_hyphal_agent import NutrientField
from brick31_multi_resource_field import MultiResourceField
from brick32_terrain_field import TerrainField
from brick33_temporal_field import TemporalField
from brick34_hazard_field import HazardField, Hazard
from brick35_world_control import (
    WorldConfig as _BaseConfig,
    WorldControl as _BaseControl,
    WorldMetrics,
    build_field as _base_build_field,
)


# ============================================================
# NutrientField3D
# ============================================================

class NutrientField3D(NutrientField):
    """3D nutrient field with trilinear sampling."""

    def __init__(self, width, height, depth, resolution=1.0, initial=0.0):
        super().__init__(width, height, resolution, initial)
        self.depth = float(depth)
        self.nz = int(self.depth / self.resolution) + 1
        self.grid = np.full((self.nx, self.ny, self.nz),
                            initial, dtype=float)

    def sample(self, x, y, *, z=0.0):
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        gz = np.clip(z / self.resolution, 0, self.nz - 1)
        i0, j0, k0 = int(np.floor(gx)), int(np.floor(gy)), int(np.floor(gz))
        i1, j1, k1 = (min(i0 + 1, self.nx - 1),
                       min(j0 + 1, self.ny - 1),
                       min(k0 + 1, self.nz - 1))
        fx, fy, fz = gx - i0, gy - j0, gz - k0
        c000, c100 = self.grid[i0, j0, k0], self.grid[i1, j0, k0]
        c010, c110 = self.grid[i0, j1, k0], self.grid[i1, j1, k0]
        c001, c101 = self.grid[i0, j0, k1], self.grid[i1, j0, k1]
        c011, c111 = self.grid[i0, j1, k1], self.grid[i1, j1, k1]
        c00 = c000 * (1 - fx) + c100 * fx
        c10 = c010 * (1 - fx) + c110 * fx
        c01 = c001 * (1 - fx) + c101 * fx
        c11 = c011 * (1 - fx) + c111 * fx
        c0 = c00 * (1 - fy) + c10 * fy
        c1 = c01 * (1 - fy) + c11 * fy
        return float(c0 * (1 - fz) + c1 * fz)

    def consume(self, x, y, amount, *, z=0.0):
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        gz = np.clip(z / self.resolution, 0, self.nz - 1)
        i0, j0, k0 = int(np.floor(gx)), int(np.floor(gy)), int(np.floor(gz))
        i1, j1, k1 = (min(i0 + 1, self.nx - 1),
                       min(j0 + 1, self.ny - 1),
                       min(k0 + 1, self.nz - 1))
        fx, fy, fz = gx - i0, gy - j0, gz - k0
        for (i, j, k, w) in [
            (i0, j0, k0, (1 - fx) * (1 - fy) * (1 - fz)),
            (i1, j0, k0, fx * (1 - fy) * (1 - fz)),
            (i0, j1, k0, (1 - fx) * fy * (1 - fz)),
            (i1, j1, k0, fx * fy * (1 - fz)),
            (i0, j0, k1, (1 - fx) * (1 - fy) * fz),
            (i1, j0, k1, fx * (1 - fy) * fz),
            (i0, j1, k1, (1 - fx) * fy * fz),
            (i1, j1, k1, fx * fy * fz),
        ]:
            self.grid[i, j, k] = max(0.0, self.grid[i, j, k] - amount * w)

    def add_gaussian(self, cx, cy, amplitude, sigma, *, z=0.0):
        xs = np.arange(self.nx) * self.resolution
        ys = np.arange(self.ny) * self.resolution
        zs = np.arange(self.nz) * self.resolution
        X, Y, Z = np.meshgrid(xs, ys, zs, indexing='ij')
        self.grid += amplitude * np.exp(
            -((X - cx) ** 2 + (Y - cy) ** 2 + (Z - z) ** 2)
            / (2 * sigma ** 2))

    def total_nutrient(self):
        return float(self.grid.sum() * self.resolution ** 3)


# ============================================================
# MultiResourceField3D
# ============================================================

class MultiResourceField3D(MultiResourceField):
    """3D multi-resource field."""

    def __init__(self, width, height, depth, resolution=1.0,
                 resources=None, initial=0.0):
        super().__init__(width, height, resolution, resources, initial)
        self.depth = float(depth)
        self._fields = {
            r: NutrientField3D(width, height, depth, resolution, initial)
            for r in self.resources
        }

    def sample(self, x, y, resource=None, *, z=0.0):
        if resource is None:
            return sum(f.sample(x, y, z=z) for f in self._fields.values())
        return self._fields[resource].sample(x, y, z=z)

    def sample_all(self, x, y, *, z=0.0):
        return {r: f.sample(x, y, z=z) for r, f in self._fields.items()}

    def consume(self, x, y, amount, resource=None, *, z=0.0):
        if resource is None:
            total = self.sample(x, y, z=z)
            if total <= 0:
                return 0.0
            actual = 0.0
            for r, f in self._fields.items():
                share = f.sample(x, y, z=z) / total
                before = f.sample(x, y, z=z)
                f.consume(x, y, amount * share, z=z)
                actual += (before - f.sample(x, y, z=z))
            return actual
        f = self._fields[resource]
        before = f.sample(x, y, z=z)
        f.consume(x, y, amount, z=z)
        return before - f.sample(x, y, z=z)

    def add_gaussian(self, cx, cy, amplitude, sigma, resource=None, *, z=0.0):
        if resource is None:
            for f in self._fields.values():
                f.add_gaussian(cx, cy, amplitude, sigma, z=z)
        else:
            self._fields[resource].add_gaussian(cx, cy, amplitude, sigma, z=z)


# ============================================================
# TerrainField3D
# ============================================================

class TerrainField3D(TerrainField):
    """3D terrain field."""

    def __init__(self, width, height, depth, resolution=1.0,
                 resources=None, initial=0.0, initial_terrain=1.0):
        super().__init__(width, height, resolution, resources, initial,
                         initial_terrain)
        self.depth = float(depth)
        self._fields = {
            r: NutrientField3D(width, height, depth, resolution, initial)
            for r in self.resources
        }
        self.nz = int(self.depth / self.resolution) + 1
        self._terrain = np.full((self.nx, self.ny, self.nz),
                                initial_terrain, dtype=float)

    def _grid_xyz(self):
        xs = np.arange(self.nx) * self.resolution
        ys = np.arange(self.ny) * self.resolution
        zs = np.arange(self.nz) * self.resolution
        return np.meshgrid(xs, ys, zs, indexing='ij')

    def terrain(self, x, y, *, z=0.0):
        gx = np.clip(x / self.resolution, 0, self.nx - 1)
        gy = np.clip(y / self.resolution, 0, self.ny - 1)
        gz = np.clip(z / self.resolution, 0, self.nz - 1)
        i0, j0, k0 = int(np.floor(gx)), int(np.floor(gy)), int(np.floor(gz))
        i1, j1, k1 = (min(i0 + 1, self.nx - 1),
                       min(j0 + 1, self.ny - 1),
                       min(k0 + 1, self.nz - 1))
        fx, fy, fz = gx - i0, gy - j0, gz - k0
        c000, c100 = self._terrain[i0, j0, k0], self._terrain[i1, j0, k0]
        c010, c110 = self._terrain[i0, j1, k0], self._terrain[i1, j1, k0]
        c001, c101 = self._terrain[i0, j0, k1], self._terrain[i1, j0, k1]
        c011, c111 = self._terrain[i0, j1, k1], self._terrain[i1, j1, k1]
        c00 = c000 * (1 - fx) + c100 * fx
        c10 = c010 * (1 - fx) + c110 * fx
        c01 = c001 * (1 - fx) + c101 * fx
        c11 = c011 * (1 - fx) + c111 * fx
        c0 = c00 * (1 - fy) + c10 * fy
        c1 = c01 * (1 - fy) + c11 * fy
        return float(c0 * (1 - fz) + c1 * fz)

    def sample(self, x, y, resource=None, *, z=0.0):
        t = self.terrain(x, y, z=z)
        if resource is None:
            return sum(f.sample(x, y, z=z) for f in self._fields.values()) * t
        return self._fields[resource].sample(x, y, z=z) * t

    def raw_sample(self, x, y, resource=None, *, z=0.0):
        if resource is None:
            return sum(f.sample(x, y, z=z) for f in self._fields.values())
        return self._fields[resource].sample(x, y, z=z)

    def add_barrier_region(self, cx, cy, radius, *, cz=None):
        X, Y, Z = self._grid_xyz()
        if cz is None:
            mask = (X - cx) ** 2 + (Y - cy) ** 2 <= radius ** 2
        else:
            mask = ((X - cx) ** 2 + (Y - cy) ** 2 + (Z - cz) ** 2
                    <= radius ** 2)
        self._terrain[mask] = 0.0

    def add_terrain_region(self, cx, cy, radius, value, *, cz=None):
        X, Y, Z = self._grid_xyz()
        if cz is None:
            mask = (X - cx) ** 2 + (Y - cy) ** 2 <= radius ** 2
        else:
            mask = ((X - cx) ** 2 + (Y - cy) ** 2 + (Z - cz) ** 2
                    <= radius ** 2)
        self._terrain[mask] = float(value)

    def set_terrain(self, x, y, value, *, z=0.0):
        i = int(round(x / self.resolution))
        j = int(round(y / self.resolution))
        k = int(round(z / self.resolution))
        if 0 <= i < self.nx and 0 <= j < self.ny and 0 <= k < self.nz:
            self._terrain[i, j, k] = float(value)


# ============================================================
# TemporalField3D
# ============================================================

class TemporalField3D(TerrainField3D):
    """3D temporal field with 3D moving sources and stochastic."""

    def __init__(self, width, height, depth, resolution=1.0,
                 resources=None, initial=0.0, initial_terrain=1.0):
        super().__init__(width, height, depth, resolution, resources,
                         initial, initial_terrain)
        self._time = 0.0
        self._seasons = {}
        self._regen = {}
        self._moving_sources = []
        self._stochastic = {}
        self._next_source_id = 0

    @property
    def time(self):
        return self._time

    def step_time(self, dt=1.0):
        self._time += dt
        self._apply_regeneration(dt)
        self._move_moving_sources(dt)
        self._apply_stochastic(dt)

    def _apply_regeneration(self, dt):
        for r, (baseline, rate) in self._regen.items():
            field = self._fields[r]
            if baseline.shape != field.grid.shape:
                continue
            alpha = min(1.0, rate * dt)
            deficit = np.maximum(0.0, baseline - field.grid)
            field.grid += deficit * alpha

    def _move_moving_sources(self, dt):
        for src in self._moving_sources:
            field = self._fields[src["resource"]]
            cx_old, cy_old, cz_old = src["cx"], src["cy"], src["cz"]
            cx_new = cx_old + src["vx"] * dt
            cy_new = cy_old + src["vy"] * dt
            cz_new = cz_old + src["vz"] * dt
            xs = np.arange(field.nx) * field.resolution
            ys = np.arange(field.ny) * field.resolution
            zs = np.arange(field.nz) * field.resolution
            X, Y, Z = np.meshgrid(xs, ys, zs, indexing='ij')
            old_g = src["amp"] * np.exp(
                -((X - cx_old) ** 2 + (Y - cy_old) ** 2
                  + (Z - cz_old) ** 2) / (2 * src["sigma"] ** 2))
            new_g = src["amp"] * np.exp(
                -((X - cx_new) ** 2 + (Y - cy_new) ** 2
                  + (Z - cz_new) ** 2) / (2 * src["sigma"] ** 2))
            field.grid += (new_g - old_g)
            field.grid = np.clip(field.grid, 0.0, None)
            src["cx"], src["cy"], src["cz"] = cx_new, cy_new, cz_new

    def _apply_stochastic(self, dt):
        for r, (rate, mag_std, rng) in self._stochastic.items():
            expected = rate * dt
            if expected >= 1.0:
                n_events = int(expected)
            elif rng.random() < expected:
                n_events = 1
            else:
                n_events = 0
            for _ in range(n_events):
                field = self._fields[r]
                x = rng.uniform(0, self.width)
                y = rng.uniform(0, self.height)
                z = rng.uniform(0, self.depth)
                magnitude = max(0.0, rng.normal(0, mag_std))
                field.add_gaussian(x, y, magnitude, sigma=5.0, z=z)

    def set_season(self, resource, period, amplitude, phase=0.0):
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        if period <= 0:
            raise ValueError("period must be > 0")
        self._seasons[resource] = (float(period), float(amplitude),
                                    float(phase))

    def seasonal_factor(self, resource):
        if resource not in self._seasons:
            return 1.0
        period, amplitude, phase = self._seasons[resource]
        return float(1.0 + amplitude * np.sin(
            2 * np.pi * self._time / period + phase))

    def enable_regeneration(self, resource, rate=0.01, baseline_grid=None):
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        if baseline_grid is None:
            baseline_grid = self._fields[resource].grid.copy()
        self._regen[resource] = (baseline_grid, float(rate))

    def add_moving_source(self, cx, cy, amplitude, sigma, vx, vy,
                          resource, *, cz=0.0, vz=0.0):
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        self._fields[resource].add_gaussian(cx, cy, amplitude, sigma, z=cz)
        src = {
            "id": self._next_source_id, "resource": resource,
            "cx": float(cx), "cy": float(cy), "cz": float(cz),
            "amp": float(amplitude), "sigma": float(sigma),
            "vx": float(vx), "vy": float(vy), "vz": float(vz),
        }
        self._next_source_id += 1
        self._moving_sources.append(src)
        return src["id"]

    def moving_source_position(self, source_id):
        for src in self._moving_sources:
            if src["id"] == source_id:
                return (src["cx"], src["cy"], src["cz"])
        return None

    def add_stochastic(self, resource, rate_per_unit_time, magnitude_std,
                        seed=None):
        if resource not in self._fields:
            raise ValueError(f"unknown resource: {resource}")
        rng = np.random.RandomState(seed) if seed is not None else np.random
        self._stochastic[resource] = (
            float(rate_per_unit_time), float(magnitude_std), rng)

    def sample(self, x, y, resource=None, *, z=0.0):
        if resource is None:
            return sum(self.sample(x, y, r, z=z) for r in self.resources)
        base = super().sample(x, y, resource, z=z)
        return base * self.seasonal_factor(resource)


# ============================================================
# Hazard3D + HazardField3D
# ============================================================

class Hazard3D(Hazard):
    """3D hazard with sphere shape."""

    def __init__(self, id, kind, cx, cy, cz, radius, start_time, duration,
                 **params):
        super().__init__(id, kind, cx, cy, radius, start_time, duration,
                         **params)
        self.cz = float(cz)

    def covers(self, x, y, time, z=0.0):
        r = self.current_radius(time)
        return ((x - self.cx) ** 2 + (y - self.cy) ** 2
                + (z - self.cz) ** 2 <= r * r)


class HazardField3D(TemporalField3D):
    """3D hazards (spherical)."""

    def __init__(self, width, height, depth, resolution=1.0,
                 resources=None, initial=0.0, initial_terrain=1.0):
        super().__init__(width, height, depth, resolution, resources,
                         initial, initial_terrain)
        self._hazards = []
        self._next_hazard_id = 0

    def _add_hazard(self, kind, cx, cy, radius, duration,
                    start_time=None, cz=0.0, **params):
        if start_time is None:
            start_time = self._time
        h = Hazard3D(self._next_hazard_id, kind, cx, cy, cz, radius,
                     start_time, duration, **params)
        self._next_hazard_id += 1
        self._hazards.append(h)
        return h.id

    def add_fire(self, cx, cy, radius, duration, start_time=None,
                 damage_rate=0.02, *, cz=0.0):
        return self._add_hazard("fire", cx, cy, radius, duration,
                                start_time=start_time, cz=cz,
                                damage_rate=damage_rate)

    def add_flood(self, cx, cy, radius, duration, start_time=None,
                  damage_rate=0.0, *, cz=0.0):
        return self._add_hazard("flood", cx, cy, radius, duration,
                                start_time=start_time, cz=cz,
                                damage_rate=damage_rate)

    def add_drought(self, cx, cy, radius, duration, severity=0.5,
                    start_time=None, damage_rate=0.0, *, cz=0.0):
        return self._add_hazard("drought", cx, cy, radius, duration,
                                start_time=start_time, cz=cz,
                                severity=severity,
                                damage_rate=damage_rate)

    def add_blight(self, cx, cy, radius, duration, spread_rate=0.0,
                   start_time=None, damage_rate=0.1, *, cz=0.0):
        return self._add_hazard("blight", cx, cy, radius, duration,
                                start_time=start_time, cz=cz,
                                spread_rate=spread_rate,
                                damage_rate=damage_rate)

    def step_time(self, dt=1.0):
        TemporalField3D.step_time(self, dt)
        for h in self._hazards:
            if h.is_active(self._time) and h.kind == "fire":
                self._burn_region(h)

    def _burn_region(self, h):
        X, Y, Z = self._grid_xyz()
        cz = getattr(h, 'cz', 0.0)
        mask = (X - h.cx) ** 2 + (Y - h.cy) ** 2 + (Z - cz) ** 2 <= h.radius ** 2
        for r in self.resources:
            f = self._fields[r]
            f.grid[mask] = 0.0
            if r in self._regen:
                baseline, rate = self._regen[r]
                baseline[mask] = 0.0
                self._regen[r] = (baseline, rate)

    def hazard_terrain_factor(self, x, y, z=0.0):
        for h in self._hazards:
            if not h.is_active(self._time):
                continue
            if h.kind in ("fire", "flood"):
                if h.covers(x, y, self._time, z=z):
                    return 0.0
        return 1.0

    def hazard_sample_factor(self, x, y, z=0.0):
        factor = 1.0
        for h in self._hazards:
            if not h.is_active(self._time):
                continue
            if h.kind == "drought":
                if h.covers(x, y, self._time, z=z):
                    factor *= h.params.get("severity", 0.5)
        return factor

    def terrain(self, x, y, *, z=0.0):
        return super().terrain(x, y, z=z) * self.hazard_terrain_factor(x, y, z=z)

    def sample(self, x, y, resource=None, *, z=0.0):
        base = super().sample(x, y, resource, z=z)
        return base * self.hazard_sample_factor(x, y, z=z)

    def _agent_position(self, agent):
        if hasattr(agent, "x") and hasattr(agent, "y"):
            return (float(agent.x), float(agent.y),
                    float(getattr(agent, "z", 0.0)))
        if hasattr(agent, "agent"):
            a = agent.agent
            return (float(a.x), float(a.y),
                    float(getattr(a, "z", 0.0)))
        return None, None, None

    def damage_agents(self, agents, dt=1.0):
        for agent in agents:
            x, y, z = self._agent_position(agent)
            if x is None:
                continue
            total_dmg = 0.0
            for h in self._hazards:
                if not h.is_active(self._time):
                    continue
                if isinstance(h, Hazard3D):
                    if h.covers(x, y, self._time, z=z):
                        total_dmg += h.damage_rate() * dt
                else:
                    if h.covers(x, y, self._time):
                        total_dmg += h.damage_rate() * dt
            if total_dmg > 0:
                if hasattr(agent, "regulator") and hasattr(
                        agent.regulator, "integrity"):
                    agent.regulator.integrity = max(
                        0.0, agent.regulator.integrity - total_dmg)
                elif hasattr(agent, "integrity"):
                    agent.integrity = max(0.0, agent.integrity - total_dmg)

    def hazards_at(self, x, y, z=0.0):
        return [h for h in self._hazards
                if h.is_active(self._time) and h.covers(x, y, self._time, z=z)]


# ============================================================
# WorldConfig3D + dispatch
# ============================================================

@dataclass
class WorldConfig3D(_BaseConfig):
    """WorldConfig with depth parameter for 3D worlds."""
    depth: float = 0.0

    def __post_init__(self):
        if self.depth > 0:
            self.dimensions = 3


def _build_field_3d(config):
    field = HazardField3D(
        config.width, config.height, config.depth, config.resolution,
        resources=list(config.resources),
        initial=config.initial_nutrient,
        initial_terrain=config.initial_terrain,
    )
    for src in config.gaussian_sources:
        field.add_gaussian(
            src["cx"], src["cy"], src["amplitude"], src["sigma"],
            resource=src.get("resource"),
            z=src.get("cz", 0.0))
    for b in config.barriers:
        if "x1" in b:
            if "z1" in b:
                # Skip 3D segments — not implemented; use region
                continue
            field.add_barrier_segment(
                b["x1"], b["y1"], b["x2"], b["y2"],
                thickness=b.get("thickness", 3.0))
        else:
            field.add_barrier_region(
                b["cx"], b["cy"], b["radius"], cz=b.get("cz"))
    for tr in config.terrain_regions:
        field.add_terrain_region(
            tr["cx"], tr["cy"], tr["radius"], tr["value"],
            cz=tr.get("cz"))
    for resource, season in config.seasons.items():
        field.set_season(resource, season["period"], season["amplitude"],
                        phase=season.get("phase", 0.0))
    for resource, regen in config.regeneration.items():
        field.enable_regeneration(resource, rate=regen["rate"])
    for src in config.moving_sources:
        field.add_moving_source(
            src["cx"], src["cy"], src["amplitude"], src["sigma"],
            src["vx"], src["vy"], src["resource"],
            cz=src.get("cz", 0.0), vz=src.get("vz", 0.0))
    for resource, stoch in config.stochastic.items():
        field.add_stochastic(
            resource, stoch["rate"], stoch["magnitude_std"],
            seed=stoch.get("seed"))
    for h in config.hazards:
        kind = h["kind"]
        common = dict(
            cx=h["cx"], cy=h["cy"], radius=h["radius"],
            duration=h["duration"], start_time=h.get("start_time"),
            cz=h.get("cz", 0.0))
        params = dict(h.get("params", {}))
        if kind == "fire":
            field.add_fire(**common,
                           damage_rate=params.get("damage_rate", 0.02))
        elif kind == "flood":
            field.add_flood(**common,
                            damage_rate=params.get("damage_rate", 0.0))
        elif kind == "drought":
            field.add_drought(**common,
                              severity=params.get("severity", 0.5),
                              damage_rate=params.get("damage_rate", 0.0))
        elif kind == "blight":
            field.add_blight(**common,
                             spread_rate=params.get("spread_rate", 0.0),
                             damage_rate=params.get("damage_rate", 0.1))
    return field


def build_field_3d(config):
    """Dispatcher: 2D config → 2D field, 3D config → 3D field."""
    if config.dimensions == 2:
        return _base_build_field(config)
    elif config.dimensions == 3:
        if config.depth <= 0:
            raise ValueError("3D config requires depth > 0")
        return _build_field_3d(config)
    else:
        raise NotImplementedError(
            f"dimensions={config.dimensions} not supported")


class WorldControl3D(_BaseControl):
    """Control layer that supports 3D configs."""

    def __init__(self, config, auto_hazard_damage=True):
        self.config = config
        self.field = build_field_3d(config)
        self.metrics = WorldMetrics()
        self.time_scale = float(config.time_scale)
        self.auto_hazard_damage = bool(auto_hazard_damage)
        self._step_count = 0

    def reset(self):
        self.field = build_field_3d(self.config)
        self.metrics = WorldMetrics()
        self._step_count = 0


# ============================================================
# Validation Tests
# ============================================================

def test_nutrient_3d_sampling():
    f = NutrientField3D(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 10.0, z=50)
    assert f.sample(50, 50, z=50) > 9.0
    assert f.sample(50, 50) < 0.1  # z=0 slice, far from source
    print(f"  PASS 3D sampling          peak={f.sample(50, 50, z=50):.2f}")


def test_nutrient_3d_consume():
    f = NutrientField3D(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 10.0, z=50)
    before = f.sample(50, 50, z=50)
    f.consume(50, 50, 1.0, z=50)
    after = f.sample(50, 50, z=50)
    assert after < before - 0.5
    print(f"  PASS 3D consume          {before:.2f} -> {after:.2f}")


def test_nutrient_3d_total():
    f = NutrientField3D(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 10.0, z=50)
    total = f.total_nutrient()
    assert total > 0
    print(f"  PASS 3D total            {total:.1f}")


def test_multi_resource_3d():
    f = MultiResourceField3D(100, 100, 100, resources=["carbon", "nitrogen"])
    f.add_gaussian(50, 50, 10.0, 10.0, resource="carbon", z=50)
    f.add_gaussian(50, 50, 5.0, 10.0, resource="nitrogen", z=50)
    assert abs(f.sample(50, 50, "carbon", z=50) - 10.0) < 0.5
    assert abs(f.sample(50, 50, "nitrogen", z=50) - 5.0) < 0.5
    print(f"  PASS multi-resource 3D")


def test_terrain_3d():
    f = TerrainField3D(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 10.0, z=50)
    f.add_barrier_region(50, 50, 10, cz=50)
    assert f.terrain(50, 50, z=50) < 0.5
    assert f.sample(50, 50, z=50) < 5.0
    assert f.sample(50, 50, z=0) > 9.0  # barrier is sphere at z=50, not z=0
    print(f"  PASS terrain 3D sphere")


def test_temporal_3d_moving_source():
    f = TemporalField3D(100, 100, 100)
    src_id = f.add_moving_source(50, 50, 10.0, 10.0, 0.5, 0.0, "carbon",
                                  cz=50, vz=0.3)
    pos0 = f.moving_source_position(src_id)
    f.step_time(dt=10.0)
    pos1 = f.moving_source_position(src_id)
    assert abs(pos1[0] - 55.0) < 1e-6
    assert abs(pos1[2] - 53.0) < 1e-6
    print(f"  PASS moving source 3D    {pos0} -> {pos1}")


def test_hazard_3d_fire():
    f = HazardField3D(100, 100, 100)
    f.add_gaussian(50, 50, 10.0, 10.0, z=50)
    f.add_fire(50, 50, 10, duration=5, cz=50)
    # Fire at z=50: sample at z=50 is 0; sample at z=0 unaffected
    assert f.sample(50, 50, z=50) == 0.0
    assert f.sample(50, 50, z=0) > 5.0
    print(f"  PASS hazard 3D fire")


def test_hazard_3d_sphere_boundary():
    f = HazardField3D(100, 100, 100)
    f.add_drought(50, 50, 10, duration=20, severity=0.3, cz=50)
    # Point at (50, 50, 55): distance 5 < radius 10 → inside
    assert f.hazard_sample_factor(50, 50, z=55) < 0.5
    # Point at (50, 50, 65): distance 15 > 10 → outside
    assert f.hazard_sample_factor(50, 50, z=65) == 1.0
    print(f"  PASS sphere boundary")


def test_config_3d_infers_dimensions():
    config = WorldConfig3D(width=100, height=100, depth=50)
    assert config.dimensions == 3
    print(f"  PASS config infers 3D    dimensions={config.dimensions}")


def test_build_field_3d():
    config = WorldConfig3D(width=100, height=100, depth=50,
                            resources=["carbon"],
                            gaussian_sources=[
                                {"cx": 50, "cy": 50, "cz": 25,
                                 "amplitude": 10.0, "sigma": 15.0,
                                 "resource": "carbon"}])
    field = build_field_3d(config)
    assert isinstance(field, HazardField3D)
    assert field.depth == 50
    assert field.sample(50, 50, "carbon", z=25) > 9.0
    print(f"  PASS build_field_3d")


def test_control_3d_basic():
    config = WorldConfig3D(width=100, height=100, depth=50,
                            resources=["carbon"])
    ctrl = WorldControl3D(config)
    ctrl.run(n_steps=10, dt=1.0)
    assert ctrl.field.time == 10.0
    print(f"  PASS control 3D          time={ctrl.field.time}")


def test_backward_compat_2d():
    config = WorldConfig3D(width=100, height=100)  # depth=0 → 2D
    field = build_field_3d(config)
    assert not isinstance(field, HazardField3D)
    print(f"  PASS backward compat 2D  type={type(field).__name__}")


def test_2d_agent_on_3d_field():
    """2D HyphalAgent operates on 3D field at z=0 slice."""
    from brick1_hyphal_agent import HyphalAgent
    np.random.seed(0)
    f = HazardField3D(100, 100, 50, resources=["carbon"])
    f.add_gaussian(50, 50, 10.0, 15.0, resource="carbon", z=0)
    agent = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.02,
                        consumption_rate=0.005)
    for _ in range(100):
        agent.step(f)
    assert agent.x > 30
    print(f"  PASS 2D agent on 3D      x={agent.x:.1f}")


def test_determinism():
    def run():
        f = HazardField3D(50, 50, 50, resources=["carbon"])
        f.add_gaussian(25, 25, 10.0, 5.0, resource="carbon", z=25)
        f.add_fire(25, 25, 5, duration=5, cz=25)
        f.step_time(dt=1.0)
        return round(f.sample(25, 25, "carbon", z=25), 6)
    r1 = run()
    r2 = run()
    assert r1 == r2
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    f = HazardField3D(50, 50, 50)
    for m in ("sample", "consume", "add_gaussian", "terrain",
              "add_fire", "add_barrier_region", "step_time"):
        assert hasattr(f, m) and callable(getattr(f, m))
    config = WorldConfig3D(depth=50)
    assert hasattr(config, "depth")
    assert callable(build_field_3d)
    print(f"  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 36 — 3D Field Support Validation")
    print("=" * 72)
    test_nutrient_3d_sampling()
    test_nutrient_3d_consume()
    test_nutrient_3d_total()
    test_multi_resource_3d()
    test_terrain_3d()
    test_temporal_3d_moving_source()
    test_hazard_3d_fire()
    test_hazard_3d_sphere_boundary()
    test_config_3d_infers_dimensions()
    test_build_field_3d()
    test_control_3d_basic()
    test_backward_compat_2d()
    test_2d_agent_on_3d_field()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


if __name__ == "__main__":
    run_all_tests()
