"""
brick35_world_control.py
========================
Brick 35: World Simulation Control Console.

Unified configuration, control, and introspection layer for the
entire simulation environment.  Wraps Bricks 31-34 behind a
single-parameter time control and a JSON-serializable config.

  - WorldConfig: serialize/deserialize all environment parameters
  - WorldControl: run(), step(), set_time_scale(), add_hazard()
  - WorldMetrics: time, hazards fired, resource history
  - build_field(config): one-call field construction
  - Scenario templates and parameter sweeps
  - Dimensionality placeholder (2D; 3D reserved)

Dependency: brick1, brick31, brick32, brick33, brick34.
"""

import json
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any
from itertools import product
import numpy as np
from brick1_hyphal_agent import HyphalAgent
from brick34_hazard_field import HazardField, Hazard


# ============================================================
# WorldConfig
# ============================================================

def _to_python(v):
    """Recursively convert numpy scalars/arrays to Python types."""
    if isinstance(v, dict):
        return {k: _to_python(val) for k, val in v.items()}
    if isinstance(v, list):
        return [_to_python(x) for x in v]
    if hasattr(v, "item") and callable(v.item):
        try:
            return v.item()
        except Exception:
            pass
    if hasattr(v, "tolist"):
        return v.tolist()
    return v


@dataclass
class WorldConfig:
    # Dimensions
    width: float = 100.0
    height: float = 100.0
    resolution: float = 1.0
    dimensions: int = 2

    # Resources
    resources: List[str] = field(
        default_factory=lambda: ["carbon", "nitrogen"])
    initial_nutrient: float = 0.0
    initial_terrain: float = 1.0

    # Gaussian sources
    gaussian_sources: List[Dict[str, Any]] = field(default_factory=list)

    # Barriers (segments {x1,y1,x2,y2,thickness} or regions {cx,cy,radius})
    barriers: List[Dict[str, Any]] = field(default_factory=list)

    # Terrain regions ({cx, cy, radius, value})
    terrain_regions: List[Dict[str, Any]] = field(default_factory=list)

    # Seasonal cycles ({resource: {period, amplitude, phase}})
    seasons: Dict[str, Dict[str, float]] = field(default_factory=dict)

    # Regeneration ({resource: {rate}})
    regeneration: Dict[str, Dict[str, float]] = field(default_factory=dict)

    # Moving sources ({cx, cy, amplitude, sigma, vx, vy, resource})
    moving_sources: List[Dict[str, Any]] = field(default_factory=list)

    # Stochastic ({resource: {rate, magnitude_std, seed}})
    stochastic: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # Hazards ({kind, cx, cy, radius, duration, start_time, params})
    hazards: List[Dict[str, Any]] = field(default_factory=list)

    # Simulation control
    time_scale: float = 1.0
    random_seed: Optional[int] = None

    # --------------------------------------------------------
    # Serialization
    # --------------------------------------------------------
    def to_dict(self):
        return _to_python(asdict(self))

    @classmethod
    def from_dict(cls, d):
        return cls(**d)

    def to_json(self):
        return json.dumps(self.to_dict())

    @classmethod
    def from_json(cls, s):
        return cls.from_dict(json.loads(s))

    def __repr__(self):
        return (
            f"WorldConfig(size={self.width}x{self.height}, "
            f"resources={self.resources}, "
            f"sources={len(self.gaussian_sources)}, "
            f"hazards={len(self.hazards)}, "
            f"time_scale={self.time_scale})"
        )


# ============================================================
# Field construction
# ============================================================

def _add_hazard_from_dict(field, h):
    kind = h["kind"]
    params = dict(h.get("params", {}))
    common = dict(
        cx=h["cx"], cy=h["cy"], radius=h["radius"],
        duration=h["duration"], start_time=h.get("start_time"))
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
    else:
        raise ValueError(f"unknown hazard kind: {kind}")


def build_field(config: WorldConfig) -> HazardField:
    """Construct a HazardField from a WorldConfig."""
    if config.dimensions != 2:
        raise NotImplementedError(
            f"Only 2D supported currently; got dimensions={config.dimensions}")

    field = HazardField(
        config.width, config.height, config.resolution,
        resources=list(config.resources),
        initial=config.initial_nutrient,
        initial_terrain=config.initial_terrain,
    )

    for src in config.gaussian_sources:
        field.add_gaussian(
            src["cx"], src["cy"], src["amplitude"], src["sigma"],
            resource=src.get("resource"))

    for b in config.barriers:
        if "x1" in b:
            field.add_barrier_segment(
                b["x1"], b["y1"], b["x2"], b["y2"],
                thickness=b.get("thickness", 3.0))
        else:
            field.add_barrier_region(b["cx"], b["cy"], b["radius"])

    for tr in config.terrain_regions:
        field.add_terrain_region(
            tr["cx"], tr["cy"], tr["radius"], tr["value"])

    for resource, season in config.seasons.items():
        field.set_season(
            resource, season["period"], season["amplitude"],
            phase=season.get("phase", 0.0))

    for resource, regen in config.regeneration.items():
        field.enable_regeneration(resource, rate=regen["rate"])

    for src in config.moving_sources:
        field.add_moving_source(
            src["cx"], src["cy"], src["amplitude"], src["sigma"],
            src["vx"], src["vy"], src["resource"])

    for resource, stoch in config.stochastic.items():
        field.add_stochastic(
            resource, stoch["rate"], stoch["magnitude_std"],
            seed=stoch.get("seed"))

    for h in config.hazards:
        _add_hazard_from_dict(field, h)

    return field


# ============================================================
# WorldMetrics
# ============================================================

class WorldMetrics:
    """Passive observer tracking world state over time."""

    def __init__(self):
        self.time_elapsed = 0.0
        self.steps_run = 0
        self.hazards_fired = []
        self._seen_hazard_ids = set()
        self.resource_history = []
        self.active_hazard_history = []

    def record_step(self, field, dt):
        self.time_elapsed += dt
        self.steps_run += 1

        for h in field.active_hazards():
            if h.id not in self._seen_hazard_ids:
                self._seen_hazard_ids.add(h.id)
                self.hazards_fired.append({
                    "time": float(field.time),
                    "id": int(h.id),
                    "kind": h.kind,
                    "cx": float(h.cx),
                    "cy": float(h.cy),
                    "radius": float(h.radius),
                })

        totals = {r: float(v) for r, v in field.total_all().items()}
        self.resource_history.append({
            "time": float(field.time),
            "totals": totals,
        })
        self.active_hazard_history.append({
            "time": float(field.time),
            "ids": [int(h.id) for h in field.active_hazards()],
        })

    def summary(self):
        return {
            "time_elapsed": float(self.time_elapsed),
            "steps_run": int(self.steps_run),
            "hazards_fired_count": len(self.hazards_fired),
            "hazards_fired": list(self.hazards_fired),
        }


# ============================================================
# WorldControl
# ============================================================

class WorldControl:
    """The simulation console.  Owns a field + config + metrics."""

    def __init__(self, config: WorldConfig, auto_hazard_damage: bool = True):
        self.config = config
        self.field = build_field(config)
        self.metrics = WorldMetrics()
        self.time_scale = float(config.time_scale)
        self.auto_hazard_damage = bool(auto_hazard_damage)
        self._step_count = 0

    # --------------------------------------------------------
    # Stepping
    # --------------------------------------------------------
    def step(self, dt: float = 1.0):
        """Advance field by dt * time_scale."""
        effective_dt = dt * self.time_scale
        self.field.step_time(dt=effective_dt)
        self.metrics.record_step(self.field, effective_dt)
        self._step_count += 1

    def run(self, n_steps: int = 100, dt: float = 1.0):
        """Advance field for n_steps."""
        for _ in range(n_steps):
            self.step(dt)
        return self.metrics.summary()

    def run_with_agents(self, agents, n_steps: int = 100, dt: float = 1.0):
        """Advance field + agents together."""
        for _ in range(n_steps):
            effective_dt = dt * self.time_scale
            for a in agents:
                a.step(self.field, effective_dt)
            self.field.step_time(dt=effective_dt)
            if self.auto_hazard_damage:
                self.field.damage_agents(agents, effective_dt)
            self.metrics.record_step(self.field, effective_dt)
            self._step_count += 1
        return self.metrics.summary()

    # --------------------------------------------------------
    # Runtime control
    # --------------------------------------------------------
    def set_time_scale(self, scale: float):
        self.time_scale = float(scale)
        self.config.time_scale = self.time_scale

    def add_hazard(self, kind, cx, cy, radius, duration,
                   start_time=None, **params):
        h_dict = {
            "kind": kind, "cx": cx, "cy": cy, "radius": radius,
            "duration": duration, "start_time": start_time,
            "params": dict(params),
        }
        _add_hazard_from_dict(self.field, h_dict)
        self.config.hazards.append(h_dict)

    def remove_hazard(self, hazard_id: int):
        self.field.remove_hazard(hazard_id)

    def reset(self):
        """Rebuild field from config.  Metrics reset."""
        self.field = build_field(self.config)
        self.metrics = WorldMetrics()
        self._step_count = 0

    # --------------------------------------------------------
    # Introspection
    # --------------------------------------------------------
    def get_field(self):
        return self.field

    def snapshot(self):
        """Lightweight snapshot — config + metrics + step count.
        Full field state (grids) not included; use config to
        reconstruct."""
        return {
            "config": self.config.to_dict(),
            "field_time": float(self.field.time),
            "step_count": int(self._step_count),
            "metrics": {
                "time_elapsed": float(self.metrics.time_elapsed),
                "steps_run": int(self.metrics.steps_run),
                "hazards_fired": list(self.metrics.hazards_fired),
                "resource_history": list(self.metrics.resource_history),
            },
        }

    def get_report(self):
        return {
            "config_summary": {
                "width": self.config.width,
                "height": self.config.height,
                "resources": list(self.config.resources),
                "hazards_configured": len(self.config.hazards),
                "seasons": list(self.config.seasons.keys()),
                "regeneration": list(self.config.regeneration.keys()),
                "time_scale": self.time_scale,
            },
            "field_time": float(self.field.time),
            "steps_run": int(self._step_count),
            "active_hazards": len(self.field.active_hazards()),
            "metrics": self.metrics.summary(),
            "resource_totals": {r: float(v)
                                for r, v in self.field.total_all().items()},
        }

    def __repr__(self):
        return (
            f"WorldControl(size={self.field.width}x{self.field.height}, "
            f"time={self.field.time:.2f}, "
            f"time_scale={self.time_scale}, "
            f"active_hazards={len(self.field.active_hazards())})"
        )


# ============================================================
# Scenario templates
# ============================================================

def scenario_empty(resources=None):
    return WorldConfig(
        width=100, height=100,
        resources=resources or ["carbon"],
        gaussian_sources=[
            {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
             "resource": (resources or ["carbon"])[0]},
        ],
    )


def scenario_seasonal_carbon(period=50, amplitude=0.5):
    return WorldConfig(
        width=100, height=100,
        resources=["carbon", "nitrogen"],
        gaussian_sources=[
            {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
             "resource": "carbon"},
            {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
             "resource": "nitrogen"},
        ],
        seasons={
            "carbon": {"period": period, "amplitude": amplitude,
                       "phase": 0.0},
            "nitrogen": {"period": period * 2, "amplitude": amplitude,
                         "phase": 0.0},
        },
    )


def scenario_fire_test():
    return WorldConfig(
        width=100, height=100,
        resources=["carbon"],
        gaussian_sources=[
            {"cx": 30, "cy": 50, "amplitude": 10.0, "sigma": 10.0,
             "resource": "carbon"},
            {"cx": 70, "cy": 50, "amplitude": 10.0, "sigma": 10.0,
             "resource": "carbon"},
        ],
        hazards=[
            {"kind": "fire", "cx": 30, "cy": 50, "radius": 10,
             "duration": 20, "start_time": 5,
             "params": {"damage_rate": 0.02}},
        ],
    )


def scenario_full():
    """All environment features in one scenario."""
    return WorldConfig(
        width=100, height=100,
        resources=["carbon", "nitrogen"],
        initial_terrain=1.0,
        gaussian_sources=[
            {"cx": 20, "cy": 50, "amplitude": 10.0, "sigma": 10.0,
             "resource": "carbon"},
            {"cx": 80, "cy": 50, "amplitude": 10.0, "sigma": 10.0,
             "resource": "nitrogen"},
        ],
        barriers=[
            {"x1": 50, "y1": 30, "x2": 50, "y2": 70, "thickness": 3.0},
        ],
        seasons={
            "carbon": {"period": 50, "amplitude": 0.3, "phase": 0.0},
        },
        regeneration={
            "carbon": {"rate": 0.01},
        },
        stochastic={
            "nitrogen": {"rate": 0.5, "magnitude_std": 1.0, "seed": 42},
        },
        hazards=[
            {"kind": "drought", "cx": 80, "cy": 50, "radius": 15,
             "duration": 40, "start_time": 20,
             "params": {"severity": 0.4}},
            {"kind": "blight", "cx": 50, "cy": 50, "radius": 5,
             "duration": 30, "start_time": 10,
             "params": {"spread_rate": 0.5, "damage_rate": 0.05}},
        ],
    )


# ============================================================
# Parameter sweep
# ============================================================

def _set_config_param(config, key, value):
    if "." not in key:
        setattr(config, key, value)
        return
    parts = key.split(".")
    obj = config
    for p in parts[:-1]:
        if isinstance(obj, dict):
            if p not in obj:
                obj[p] = {}
            obj = obj[p]
        else:
            if not hasattr(obj, p):
                setattr(obj, p, {})
            obj = getattr(obj, p)
    if isinstance(obj, dict):
        obj[parts[-1]] = value
    else:
        setattr(obj, parts[-1], value)


def sweep_config(base_config: WorldConfig, param_sweeps: Dict[str, List]):
    """Iterate over config space.  param_sweeps maps param name →
    list of values.  Supports dotted paths like 'seasons.carbon.period'."""
    keys = list(param_sweeps.keys())
    values = [param_sweeps[k] for k in keys]
    for combo in product(*values):
        config = WorldConfig.from_dict(base_config.to_dict())
        for key, val in zip(keys, combo):
            _set_config_param(config, key, val)
        yield config


# ============================================================
# Validation Tests
# ============================================================

def test_config_default():
    config = WorldConfig()
    f = build_field(config)
    assert f.width == 100 and f.height == 100
    assert f.resources == ["carbon", "nitrogen"]
    print("  PASS config default")


def test_config_custom():
    config = WorldConfig(
        width=200, height=200, resolution=2.0,
        resources=["carbon", "nitrogen", "water"],
        initial_nutrient=1.0, initial_terrain=0.8)
    f = build_field(config)
    assert f.width == 200 and f.resolution == 2.0
    assert f.resources == ["carbon", "nitrogen", "water"]
    print("  PASS config custom")


def test_config_serialization():
    config = WorldConfig(
        width=150, height=150,
        resources=["carbon", "nitrogen"],
        gaussian_sources=[
            {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
             "resource": "carbon"},
        ],
        seasons={"carbon": {"period": 50, "amplitude": 0.5, "phase": 0.0}},
        hazards=[
            {"kind": "fire", "cx": 30, "cy": 30, "radius": 10,
             "duration": 20, "start_time": 5,
             "params": {"damage_rate": 0.02}},
        ])
    config2 = WorldConfig.from_dict(config.to_dict())
    assert config2.width == config.width
    assert config2.seasons == config.seasons
    assert config2.hazards == config.hazards
    print("  PASS config serialization")


def test_config_json_roundtrip():
    config = scenario_seasonal_carbon()
    s = config.to_json()
    config2 = WorldConfig.from_json(s)
    assert config2.seasons == config.seasons
    print("  PASS config json roundtrip")


def test_build_field_all_features():
    config = scenario_full()
    f = build_field(config)
    assert f.raw_sample(20, 50, "carbon") > 5.0
    assert f.raw_sample(80, 50, "nitrogen") > 5.0
    assert f.terrain(50, 50) < 0.1
    assert "carbon" in f._seasons
    assert "carbon" in f._regen
    assert len(f._hazards) == 2
    print("  PASS all features built")


def test_control_step_advances_time():
    ctrl = WorldControl(WorldConfig())
    assert ctrl.field.time == 0.0
    ctrl.step(dt=1.0)
    assert ctrl.field.time == 1.0
    ctrl.step(dt=2.0)
    assert ctrl.field.time == 3.0
    print("  PASS step advances time")


def test_time_scale():
    ctrl = WorldControl(WorldConfig(time_scale=2.0))
    ctrl.step(dt=1.0)
    assert ctrl.field.time == 2.0
    print("  PASS time_scale=2.0")


def test_time_scale_runtime_change():
    ctrl = WorldControl(WorldConfig())
    ctrl.step(dt=1.0)
    ctrl.set_time_scale(3.0)
    ctrl.step(dt=1.0)
    assert ctrl.field.time == 4.0
    print("  PASS time_scale runtime change")


def test_time_scale_zero():
    ctrl = WorldControl(WorldConfig(time_scale=0.0))
    ctrl.run(n_steps=10, dt=1.0)
    assert ctrl.field.time == 0.0
    print("  PASS time_scale=0 paused")


def test_run_n_steps():
    ctrl = WorldControl(WorldConfig())
    ctrl.run(n_steps=10, dt=1.0)
    assert ctrl.field.time == 10.0
    assert ctrl._step_count == 10
    print("  PASS run 10 steps")


def test_run_with_agents():
    config = WorldConfig()
    config.gaussian_sources = [
        {"cx": 80, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
         "resource": "carbon"},
        {"cx": 80, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
         "resource": "nitrogen"},
    ]
    ctrl = WorldControl(config)
    agent = HyphalAgent(20, 50, heading=0.0, speed=0.5, noise=0.02,
                         consumption_rate=0.005)
    ctrl.run_with_agents([agent], n_steps=200, dt=1.0)
    assert agent.x > 40, f"agent didn't move: x={agent.x}"
    print(f"  PASS run with agents     x={agent.x:.1f}")


def test_add_hazard_runtime():
    ctrl = WorldControl(WorldConfig())
    ctrl.add_hazard("fire", cx=50, cy=50, radius=10, duration=20)
    assert len(ctrl.field._hazards) == 1
    print("  PASS add hazard runtime")


def test_remove_hazard_runtime():
    config = WorldConfig(
        resources=["carbon"],
        hazards=[{"kind": "fire", "cx": 50, "cy": 50, "radius": 10,
                  "duration": 20, "start_time": 0, "params": {}}])
    ctrl = WorldControl(config)
    assert len(ctrl.field._hazards) == 1
    ctrl.remove_hazard(0)
    assert len(ctrl.field._hazards) == 0
    print("  PASS remove hazard runtime")


def test_metrics_track_time():
    ctrl = WorldControl(WorldConfig())
    ctrl.run(n_steps=10, dt=2.0)
    assert ctrl.metrics.time_elapsed == 20.0
    assert ctrl.metrics.steps_run == 10
    print(f"  PASS metrics time        {ctrl.metrics.time_elapsed}")


def test_metrics_track_hazards():
    config = WorldConfig(
        resources=["carbon"],
        hazards=[{"kind": "fire", "cx": 50, "cy": 50, "radius": 10,
                  "duration": 10, "start_time": 5, "params": {}}])
    ctrl = WorldControl(config)
    ctrl.run(n_steps=20, dt=1.0)
    assert len(ctrl.metrics.hazards_fired) == 1
    assert ctrl.metrics.hazards_fired[0]["kind"] == "fire"
    print(f"  PASS metrics hazard      {ctrl.metrics.hazards_fired[0]['kind']}")


def test_metrics_resource_history():
    config = WorldConfig(
        resources=["carbon"],
        gaussian_sources=[
            {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
             "resource": "carbon"}])
    ctrl = WorldControl(config)
    ctrl.run(n_steps=5, dt=1.0)
    assert len(ctrl.metrics.resource_history) == 5
    assert "carbon" in ctrl.metrics.resource_history[0]["totals"]
    print(f"  PASS resource history    {len(ctrl.metrics.resource_history)}")


def test_get_report():
    ctrl = WorldControl(scenario_fire_test())
    ctrl.run(n_steps=30, dt=1.0)
    report = ctrl.get_report()
    assert report["steps_run"] == 30
    assert "config_summary" in report
    assert "metrics" in report
    assert "resource_totals" in report
    print(f"  PASS report              steps={report['steps_run']}")


def test_reset():
    config = WorldConfig(
        resources=["carbon"],
        gaussian_sources=[
            {"cx": 50, "cy": 50, "amplitude": 10.0, "sigma": 15.0,
             "resource": "carbon"}])
    ctrl = WorldControl(config)
    ctrl.run(n_steps=10, dt=1.0)
    assert ctrl.field.time > 0
    ctrl.reset()
    assert ctrl.field.time == 0.0
    assert ctrl._step_count == 0
    print("  PASS reset")


def test_backward_compat_default():
    config = WorldConfig()
    f1 = build_field(config)
    f2 = HazardField(100, 100)
    for (x, y) in [(20, 20), (50, 50), (80, 80)]:
        assert abs(f1.sample(x, y) - f2.sample(x, y)) < 1e-9
    print("  PASS backward compat     identical to HazardField")


def test_scenario_templates():
    for name, fn in [("empty", scenario_empty),
                     ("seasonal", scenario_seasonal_carbon),
                     ("fire", scenario_fire_test),
                     ("full", scenario_full)]:
        config = fn()
        f = build_field(config)
        assert f.width > 0
        print(f"  PASS scenario {name}")


def test_parameter_sweep():
    base = WorldConfig(width=100, height=100, resources=["carbon"])
    configs = list(sweep_config(base, {"time_scale": [0.5, 1.0, 2.0]}))
    assert len(configs) == 3
    assert [c.time_scale for c in configs] == [0.5, 1.0, 2.0]
    print("  PASS parameter sweep     3 configs")


def test_parameter_sweep_nested():
    base = WorldConfig()
    configs = list(sweep_config(base, {"initial_nutrient": [0.0, 5.0, 10.0]}))
    assert len(configs) == 3
    print("  PASS nested sweep        3 configs")


def test_determinism():
    def run():
        ctrl = WorldControl(scenario_fire_test())
        ctrl.run(n_steps=30, dt=1.0)
        return round(ctrl.field.total("carbon"), 6)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism         total={r1}")


def test_interface_consistent():
    config = WorldConfig()
    ctrl = WorldControl(config)
    for m in ("step", "run", "run_with_agents", "set_time_scale",
              "add_hazard", "remove_hazard", "reset",
              "snapshot", "get_report", "get_field"):
        assert hasattr(ctrl, m) and callable(getattr(ctrl, m))
    for m in ("to_dict", "from_dict", "to_json", "from_json"):
        assert hasattr(config, m)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 35 — World Simulation Control Console Validation")
    print("=" * 72)
    test_config_default()
    test_config_custom()
    test_config_serialization()
    test_config_json_roundtrip()
    test_build_field_all_features()
    test_control_step_advances_time()
    test_time_scale()
    test_time_scale_runtime_change()
    test_time_scale_zero()
    test_run_n_steps()
    test_run_with_agents()
    test_add_hazard_runtime()
    test_remove_hazard_runtime()
    test_metrics_track_time()
    test_metrics_track_hazards()
    test_metrics_resource_history()
    test_get_report()
    test_reset()
    test_backward_compat_default()
    test_scenario_templates()
    test_parameter_sweep()
    test_parameter_sweep_nested()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Show the control console driving a full scenario."""
    import matplotlib.pyplot as plt

    config = scenario_full()
    print("Scenario configuration:")
    print(f"  {config}")
    print()

    ctrl = WorldControl(config)
    times = [0, 20, 50]
    snapshots = []

    for target_t in times:
        while ctrl.field.time < target_t:
            ctrl.step(dt=1.0)
        snapshots.append({
            "time": ctrl.field.time,
            "carbon": ctrl.field.resource_grid("carbon").copy(),
            "nitrogen": ctrl.field.resource_grid("nitrogen").copy(),
            "active": [(h.kind, h.cx, h.cy,
                        h.current_radius(ctrl.field.time))
                       for h in ctrl.field.active_hazards()],
        })

    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    for col, snap in enumerate(snapshots):
        for row, resource in enumerate(["carbon", "nitrogen"]):
            ax = axes[row, col]
            grid = snap[resource]
            cmap = "YlOrRd" if resource == "carbon" else "YlGnBu"
            im = ax.imshow(grid.T, origin="lower",
                           extent=[0, 100, 0, 100], cmap=cmap)
            plt.colorbar(im, ax=ax, label=resource)
            for (kind, cx, cy, radius) in snap["active"]:
                color = {"fire": "red", "flood": "blue",
                         "drought": "orange",
                         "blight": "purple"}[kind]
                circle = plt.Circle((cx, cy), radius, fill=False,
                                    edgecolor=color, lw=2, ls="--")
                ax.add_patch(circle)
            ax.set_title(f"{resource.capitalize()} @ t={snap['time']:.0f}")
            ax.set_aspect("equal")

    plt.suptitle("Brick 35 — World Control Console "
                 "(full scenario: sources, barrier, seasons, hazards)",
                 fontsize=13)
    plt.tight_layout()
    plt.show()

    print("\nFinal report:")
    report = ctrl.get_report()
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
