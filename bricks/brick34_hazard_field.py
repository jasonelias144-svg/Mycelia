"""
brick34_hazard_field.py
=======================
Brick 34 of the artificial mycelial network architecture.

Environmental hazards: spatially + temporally bounded events
that modify the world.

  - Fire:    blocks terrain, consumes resources permanently
  - Flood:   blocks terrain temporarily, resources intact
  - Drought: reduces sample multiplier temporarily
  - Blight:  spreads over time, damages agents (integrity)

Design principle: hazards are perception + resource mods, not
movement blockers.  Brick 32's terrain is a *perceptual* barrier
(agent sees 0 sample); Brick 34 preserves this — hazard terrain=0
means "agent sees no signal" not "agent is glued to the cell".

This means agents in fire "starve" (can't perceive resources) rather
than being instantaneously killed.  Direct damage is opt-in via
`damage_agents(agents, dt)` — blight applies damage directly.

Prepared for Brick 35 (World Simulation Control Console):
  - All hazard parameters exposed via constructor args
  - All state queryable: hazards_at(x, y), all_hazards(),
    active_hazards(), hazard_summary()
  - No hidden global state
  - damage_agents accepts arbitrary agent lists — a control
    console can drive the full simulation from outside

Dependency: brick1, brick31, brick32, brick33.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick1_hyphal_agent import HyphalAgent, NutrientField
from brick33_temporal_field import TemporalField


# ============================================================
# Brick 34a: Hazard
# ============================================================

class Hazard:
    """A spatially + temporally bounded event.

    Attributes:
        id:           unique hazard id
        kind:         "fire" | "flood" | "drought" | "blight"
        cx, cy:       center position
        radius:       initial radius (may grow for blight)
        start_time:   when hazard begins
        duration:     how long it lasts
        params:       dict of hazard-specific parameters
                      fire:    damage_rate
                      flood:   damage_rate
                      drought: severity, damage_rate
                      blight:  spread_rate, damage_rate
    """

    def __init__(self, id, kind, cx, cy, radius, start_time, duration,
                 **params):
        self.id = id
        self.kind = kind
        self.cx = float(cx)
        self.cy = float(cy)
        self.radius = float(radius)
        self.start_time = float(start_time)
        self.duration = float(duration)
        self.params = dict(params)

    @property
    def end_time(self):
        return self.start_time + self.duration

    def is_active(self, time):
        return self.start_time <= time < self.end_time

    def current_radius(self, time):
        """Current radius — grows for blight, static otherwise."""
        if self.kind == "blight" and time > self.start_time:
            elapsed = time - self.start_time
            return self.radius + self.params.get("spread_rate", 0.0) * elapsed
        return self.radius

    def covers(self, x, y, time):
        r = self.current_radius(time)
        return (x - self.cx) ** 2 + (y - self.cy) ** 2 <= r * r

    def damage_rate(self):
        return float(self.params.get("damage_rate", 0.0))


# ============================================================
# Brick 34b: HazardField
# ============================================================

class HazardField(TemporalField):
    """TemporalField + environmental hazards."""

    def __init__(self, width, height, resolution=1.0, resources=None,
                 initial=0.0, initial_terrain=1.0):
        super().__init__(width, height, resolution, resources=resources,
                         initial=initial, initial_terrain=initial_terrain)
        self._hazards = []
        self._next_hazard_id = 0

    # --------------------------------------------------------
    # Hazard creation
    # --------------------------------------------------------
    def add_fire(self, cx, cy, radius, duration, start_time=None,
                 damage_rate=0.02):
        return self._add_hazard("fire", cx, cy, radius, duration,
                                 start_time=start_time,
                                 damage_rate=damage_rate)

    def add_flood(self, cx, cy, radius, duration, start_time=None,
                  damage_rate=0.0):
        return self._add_hazard("flood", cx, cy, radius, duration,
                                 start_time=start_time,
                                 damage_rate=damage_rate)

    def add_drought(self, cx, cy, radius, duration, severity=0.5,
                    start_time=None, damage_rate=0.0):
        return self._add_hazard("drought", cx, cy, radius, duration,
                                 start_time=start_time,
                                 severity=severity,
                                 damage_rate=damage_rate)

    def add_blight(self, cx, cy, radius, duration, spread_rate=0.0,
                   start_time=None, damage_rate=0.1):
        return self._add_hazard("blight", cx, cy, radius, duration,
                                 start_time=start_time,
                                 spread_rate=spread_rate,
                                 damage_rate=damage_rate)

    def _add_hazard(self, kind, cx, cy, radius, duration,
                    start_time=None, **params):
        if start_time is None:
            start_time = self._time
        h = Hazard(self._next_hazard_id, kind, cx, cy, radius,
                    start_time, duration, **params)
        self._next_hazard_id += 1
        self._hazards.append(h)
        return h.id

    def remove_hazard(self, hazard_id):
        """Remove a hazard immediately (regardless of active state)."""
        self._hazards = [h for h in self._hazards if h.id != hazard_id]

    # --------------------------------------------------------
    # Time step (applies hazard effects)
    # --------------------------------------------------------
    def step_time(self, dt=1.0):
        super().step_time(dt)
        self._apply_hazard_effects()

    def _apply_hazard_effects(self):
        """Apply permanent effects (fire burns resources).  Temporary
        effects are via sample() / terrain() overrides — no mutation."""
        for h in self._hazards:
            if not h.is_active(self._time):
                continue
            if h.kind == "fire":
                self._burn_region(h)

    def _burn_region(self, h):
        """Set grid=0 in fire region (and update regen baseline if any)."""
        X, Y = self._grid_xy()
        mask = (X - h.cx) ** 2 + (Y - h.cy) ** 2 <= h.radius ** 2
        for r in self.resources:
            f = self._fields[r]
            f.grid[mask] = 0.0
            if r in self._regen:
                baseline, rate = self._regen[r]
                baseline[mask] = 0.0
                self._regen[r] = (baseline, rate)

    # --------------------------------------------------------
    # Perception overrides
    # --------------------------------------------------------
    def hazard_terrain_factor(self, x, y):
        """Terrain multiplier from hazards at (x, y).  0 if any
        active fire or flood covers the point, else 1."""
        for h in self._hazards:
            if not h.is_active(self._time):
                continue
            if h.kind in ("fire", "flood"):
                if h.covers(x, y, self._time):
                    return 0.0
        return 1.0

    def hazard_sample_factor(self, x, y, resource=None):
        """Sample multiplier from hazards at (x, y).  Droughts
        multiply; fires/floods contribute via terrain=0."""
        factor = 1.0
        for h in self._hazards:
            if not h.is_active(self._time):
                continue
            if h.kind == "drought":
                if h.covers(x, y, self._time):
                    factor *= h.params.get("severity", 0.5)
        return factor

    def terrain(self, x, y):
        return super().terrain(x, y) * self.hazard_terrain_factor(x, y)

    def sample(self, x, y, resource=None):
        base = super().sample(x, y, resource)
        return base * self.hazard_sample_factor(x, y, resource)

    # --------------------------------------------------------
    # Direct damage to agents
    # --------------------------------------------------------
    def damage_agents(self, agents, dt=1.0):
        """Apply direct hazard damage to a list of agents.  Only
        hazards with non-zero damage_rate (blight, optionally fire)
        cause damage.  Agents without integrity are skipped."""
        for agent in agents:
            x, y = self._agent_position(agent)
            if x is None:
                continue
            total_dmg = 0.0
            for h in self._hazards:
                if not h.is_active(self._time):
                    continue
                if not h.covers(x, y, self._time):
                    continue
                total_dmg += h.damage_rate() * dt
            if total_dmg > 0:
                self._damage_agent(agent, total_dmg)

    def _agent_position(self, agent):
        if hasattr(agent, "x") and hasattr(agent, "y"):
            return float(agent.x), float(agent.y)
        if hasattr(agent, "agent"):
            return float(agent.agent.x), float(agent.agent.y)
        return None, None

    def _damage_agent(self, agent, amount):
        if hasattr(agent, "regulator") and hasattr(agent.regulator, "integrity"):
            agent.regulator.integrity = max(
                0.0, agent.regulator.integrity - amount)
        elif hasattr(agent, "integrity"):
            agent.integrity = max(0.0, agent.integrity - amount)

    # --------------------------------------------------------
    # Query API (for control console, demos, tests)
    # --------------------------------------------------------
    def hazards_at(self, x, y):
        return [h for h in self._hazards
                if h.is_active(self._time) and h.covers(x, y, self._time)]

    def all_hazards(self):
        return list(self._hazards)

    def active_hazards(self):
        return [h for h in self._hazards if h.is_active(self._time)]

    def hazard_summary(self):
        """Full state snapshot for external inspection."""
        return [
            {"id": h.id, "kind": h.kind,
             "active": h.is_active(self._time),
             "cx": h.cx, "cy": h.cy,
             "current_radius": h.current_radius(self._time),
             "start_time": h.start_time, "end_time": h.end_time,
             "damage_rate": h.damage_rate(),
             "params": dict(h.params)}
            for h in self._hazards
        ]


# ============================================================
# Validation Tests
# ============================================================

def _make_field(resources=("carbon",), initial_terrain=1.0):
    return HazardField(100, 100, resources=list(resources),
                        initial_terrain=initial_terrain)


def _small_substrate(n=3):
    """Chain of n agents with ViabilityRegulator wrapped."""
    from brick2_viability_regulator import ViabilityRegulator
    from brick3_structural_memory import StructuralMemory
    from brick4_branching_controller import Mycelium

    mems = []
    for i in range(n):
        ag = HyphalAgent(20 + 30 * i, 50, heading=0.0, speed=0.0,
                         noise=0.0, consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.9,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else i - 1
        mem.generation = 0
        mems.append(mem)
    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {i: (None if i == 0 else i - 1) for i in range(n)}
    my.next_id = n
    my.population_history = [n]
    return my


# ----------------------------------------------------------------
# Fire tests
# ----------------------------------------------------------------

def test_fire_blocks_perception():
    """Fire sets sample to 0 in region (via terrain=0)."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    s_before = f.sample(50, 50, "carbon")
    assert s_before > 5.0
    f.add_fire(50, 50, radius=10, duration=20)
    s_during = f.sample(50, 50, "carbon")
    assert s_during == 0.0, f"fire didn't block: {s_during}"
    print(f"  PASS fire blocks perception  {s_before:.2f} -> {s_during:.2f}")


def test_fire_consumes_resources_permanently():
    """Fire zeroes the grid in region; resources stay gone after fire."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    raw_before = f.raw_sample(50, 50, "carbon")
    f.add_fire(50, 50, radius=10, duration=20)
    f.step_time(dt=1.0)
    raw_during = f.raw_sample(50, 50, "carbon")
    assert raw_during == 0.0, f"fire didn't burn: {raw_during}"
    # Advance past fire
    for _ in range(30):
        f.step_time(dt=1.0)
    assert not f.active_hazards(), "fire still active"
    raw_after = f.raw_sample(50, 50, "carbon")
    assert raw_after == 0.0, f"resources restored: {raw_after}"
    print(f"  PASS fire consumes      raw {raw_before:.2f} -> 0.0 (permanent)")


def test_fire_is_time_bounded():
    """Fire terrain block ends after duration; resources stay gone."""
    f = _make_field()
    f.add_gaussian(30, 50, amplitude=10.0, sigma=15.0, resource="carbon")
    f.add_fire(50, 50, radius=10, duration=5)
    # At t=0: fire active
    assert f.hazard_terrain_factor(50, 50) == 0.0
    # At t=5: fire expired
    for _ in range(6):
        f.step_time(dt=1.0)
    assert f.hazard_terrain_factor(50, 50) == 1.0, "fire terrain not restored"
    # But at (30, 50) - outside fire - sample should be intact
    s = f.sample(30, 50, "carbon")
    assert s > 5.0, f"outside-fire sample damaged: {s}"
    print(f"  PASS fire time-bounded  terrain restored after expiry")


# ----------------------------------------------------------------
# Flood tests
# ----------------------------------------------------------------

def test_flood_blocks_terrain():
    """Flood sets terrain=0 in region during flood."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_flood(50, 50, radius=10, duration=20)
    assert f.hazard_terrain_factor(50, 50) == 0.0
    assert f.sample(50, 50, "carbon") == 0.0
    print(f"  PASS flood blocks terrain  sample=0.0")


def test_flood_does_not_consume():
    """Flood leaves resources intact — raw stays positive."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    raw_before = f.raw_sample(50, 50, "carbon")
    f.add_flood(50, 50, radius=10, duration=20)
    for _ in range(10):
        f.step_time(dt=1.0)
    raw_during = f.raw_sample(50, 50, "carbon")
    assert abs(raw_during - raw_before) < 1e-6, \
        f"flood consumed resources: {raw_before:.2f} -> {raw_during:.2f}"
    print(f"  PASS flood no consume    raw preserved: {raw_during:.2f}")


def test_flood_restores():
    """After flood expires, sample returns to original."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    s_before = f.sample(50, 50, "carbon")
    f.add_flood(50, 50, radius=10, duration=5)
    for _ in range(6):
        f.step_time(dt=1.0)
    s_after = f.sample(50, 50, "carbon")
    assert abs(s_after - s_before) < 1e-6, \
        f"flood didn't restore: {s_before:.2f} -> {s_after:.2f}"
    print(f"  PASS flood restores      {s_before:.2f} == {s_after:.2f}")


# ----------------------------------------------------------------
# Drought tests
# ----------------------------------------------------------------

def test_drought_reduces_sample():
    """Drought multiplies sample by severity."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    s_before = f.sample(50, 50, "carbon")
    assert abs(s_before - 10.0) < 1e-3
    f.add_drought(50, 50, radius=10, duration=20, severity=0.3)
    s_during = f.sample(50, 50, "carbon")
    assert abs(s_during - 3.0) < 1e-3, f"drought factor wrong: {s_during}"
    print(f"  PASS drought reduces     {s_before:.1f} -> {s_during:.1f}")


def test_drought_does_not_consume():
    """Drought leaves resources intact."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    raw_before = f.raw_sample(50, 50, "carbon")
    f.add_drought(50, 50, radius=10, duration=20, severity=0.3)
    for _ in range(10):
        f.step_time(dt=1.0)
    raw_during = f.raw_sample(50, 50, "carbon")
    assert abs(raw_during - raw_before) < 1e-6
    print(f"  PASS drought no consume  raw preserved: {raw_during:.2f}")


def test_drought_restores():
    """After drought expires, sample returns to original."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    s_before = f.sample(50, 50, "carbon")
    f.add_drought(50, 50, radius=10, duration=5, severity=0.3)
    for _ in range(6):
        f.step_time(dt=1.0)
    s_after = f.sample(50, 50, "carbon")
    assert abs(s_after - s_before) < 1e-6
    print(f"  PASS drought restores    {s_before:.2f} == {s_after:.2f}")


# ----------------------------------------------------------------
# Blight tests
# ----------------------------------------------------------------

def test_blight_damages_agents():
    """Blight reduces agent integrity at its center."""
    f = _make_field()
    f.add_gaussian(30, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    my = _small_substrate(3)
    my.agents[0].regulator.integrity = 1.0

    f.add_blight(20, 50, radius=5, duration=20, damage_rate=0.1)
    f.damage_agents(my.agents, dt=1.0)
    assert abs(my.agents[0].regulator.integrity - 0.9) < 1e-6, \
        f"damage not applied: {my.agents[0].regulator.integrity}"
    # Agent 1 at x=50 is outside blight
    assert abs(my.agents[1].regulator.integrity - 1.0) < 1e-6, \
        f"outside agent damaged: {my.agents[1].regulator.integrity}"
    print(f"  PASS blight damages       inside=0.9, outside=1.0")


def test_blight_spreads():
    """Blight radius grows over time; catches agents further away."""
    f = _make_field()
    my = _small_substrate(3)
    # Agent 1 at x=50, initial blight at x=20 radius 5 → not covered
    f.add_blight(20, 50, radius=5, duration=30, spread_rate=2.0,
                  damage_rate=0.1)
    assert not f.active_hazards()[0].covers(50, 50, f.time)
    # Advance time — blight grows by 2/step
    for _ in range(15):
        f.step_time(dt=1.0)
    # Now radius = 5 + 2*15 = 35, agent 1 at x=50 is at distance 30 → covered
    assert f.active_hazards()[0].covers(50, 50, f.time), \
        "blight didn't spread to cover agent 1"
    print(f"  PASS blight spreads      radius 5 -> {f.active_hazards()[0].current_radius(f.time):.1f}")


def test_blight_expires():
    """Blight stops damaging after duration."""
    f = _make_field()
    my = _small_substrate(1)
    my.agents[0].regulator.integrity = 1.0
    f.add_blight(20, 50, radius=5, duration=5, damage_rate=0.1)
    # Apply damage for 3 steps
    for _ in range(3):
        f.damage_agents(my.agents, dt=1.0)
        f.step_time(dt=1.0)
    assert abs(my.agents[0].regulator.integrity - 0.7) < 1e-6
    # Advance past blight expiry
    for _ in range(5):
        f.step_time(dt=1.0)
    assert not f.active_hazards(), "blight still active"
    # No more damage
    integrity_before = my.agents[0].regulator.integrity
    f.damage_agents(my.agents, dt=1.0)
    assert abs(my.agents[0].regulator.integrity - integrity_before) < 1e-6
    print(f"  PASS blight expires      stopped at integrity={integrity_before:.2f}")


# ----------------------------------------------------------------
# Combined / query tests
# ----------------------------------------------------------------

def test_multiple_hazards_stack():
    """Fire + drought at same point: fire wins (terrain=0)."""
    f = _make_field()
    f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_fire(50, 50, radius=10, duration=20)
    f.add_drought(50, 50, radius=10, duration=20, severity=0.3)
    # Terrain is 0 (fire), sample is 0 (terrain × raw)
    assert f.hazard_terrain_factor(50, 50) == 0.0
    s = f.sample(50, 50, "carbon")
    assert s == 0.0
    print(f"  PASS hazards stack       fire + drought = 0")


def test_hazards_at_query():
    """hazards_at returns active hazards covering a point."""
    f = _make_field()
    f.add_fire(30, 30, radius=10, duration=20)
    f.add_drought(30, 30, radius=5, duration=20, severity=0.5)
    f.add_fire(80, 80, radius=10, duration=20)
    h_at = f.hazards_at(30, 30)
    assert len(h_at) == 2, f"expected 2 at (30,30): {len(h_at)}"
    h_far = f.hazards_at(80, 80)
    assert len(h_far) == 1
    h_none = f.hazards_at(10, 10)
    assert len(h_none) == 0
    print(f"  PASS hazards_at          (30,30)=2  (80,80)=1  (10,10)=0")


def test_hazard_summary():
    """hazard_summary exposes full state."""
    f = _make_field()
    f.add_fire(30, 30, radius=10, duration=20)
    f.add_drought(50, 50, radius=5, duration=30, severity=0.4)
    f.step_time(dt=15.0)
    summary = f.hazard_summary()
    assert len(summary) == 2
    fire_s = [s for s in summary if s["kind"] == "fire"][0]
    assert fire_s["active"] is True
    assert fire_s["id"] == 0
    assert fire_s["params"]["damage_rate"] == 0.02
    print(f"  PASS hazard_summary      {len(summary)} hazards, "
          f"fire active={fire_s['active']}")


def test_no_hazards_backward_compat():
    """No hazards → identical to TemporalField."""
    f1 = HazardField(100, 100, resources=["carbon"])
    f2 = TemporalField(100, 100, resources=["carbon"])
    for f in (f1, f2):
        f.add_gaussian(50, 50, amplitude=5.0, sigma=10.0, resource="carbon")
    for (x, y) in [(50, 50), (30, 30), (70, 70)]:
        assert abs(f1.sample(x, y, "carbon") -
                    f2.sample(x, y, "carbon")) < 1e-9
    print("  PASS backward compat     identical to TemporalField")


def test_determinism():
    """Same setup → same hazard behavior."""
    def run():
        f = _make_field()
        f.add_gaussian(50, 50, amplitude=10.0, sigma=10.0, resource="carbon")
        f.add_fire(50, 50, radius=10, duration=5)
        f.add_drought(50, 50, radius=5, duration=10, severity=0.5)
        for _ in range(12):
            f.step_time(dt=1.0)
        return round(f.sample(30, 50, "carbon"), 6)
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism         {r1}")


def test_interface_consistent():
    """Expected methods present."""
    f = HazardField(100, 100)
    for m in ("add_fire", "add_flood", "add_drought", "add_blight",
              "remove_hazard", "step_time", "damage_agents",
              "hazards_at", "all_hazards", "active_hazards",
              "hazard_summary", "hazard_terrain_factor",
              "hazard_sample_factor"):
        assert hasattr(f, m) and callable(getattr(f, m)), f"missing {m}"
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 34 — Environmental Hazards Validation")
    print("=" * 72)
    test_fire_blocks_perception()
    test_fire_consumes_resources_permanently()
    test_fire_is_time_bounded()
    test_flood_blocks_terrain()
    test_flood_does_not_consume()
    test_flood_restores()
    test_drought_reduces_sample()
    test_drought_does_not_consume()
    test_drought_restores()
    test_blight_damages_agents()
    test_blight_spreads()
    test_blight_expires()
    test_multiple_hazards_stack()
    test_hazards_at_query()
    test_hazard_summary()
    test_no_hazards_backward_compat()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Show all 4 hazard types at once, then evolve."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 6))

    f = HazardField(100, 100, resources=["carbon"])
    f.add_gaussian(20, 20, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_gaussian(80, 80, amplitude=10.0, sigma=10.0, resource="carbon")
    f.add_gaussian(50, 50, amplitude=5.0, sigma=8.0, resource="carbon")

    # Add all hazards
    f.add_fire(20, 20, radius=12, duration=15)               # burns carbon source
    f.add_flood(80, 80, radius=12, duration=20)               # floods other source
    f.add_drought(50, 50, radius=15, duration=25, severity=0.3)
    f.add_blight(40, 70, radius=5, duration=30, spread_rate=1.0)

    times = [0.0, 10.0, 25.0]
    for ax, t in zip(axes, times):
        # Advance to time t
        while f.time < t:
            f.step_time(dt=1.0)
        grid = f.sample(50, 50, "carbon")  # dummy to force
        # Show sample landscape
        xs = np.linspace(0, 100, 101)
        ys = np.linspace(0, 100, 101)
        X, Y = np.meshgrid(xs, ys, indexing='ij')
        Z = np.zeros_like(X)
        for i in range(101):
            for j in range(101):
                Z[i, j] = f.sample(xs[i], ys[j], "carbon")
        im = ax.imshow(Z.T, origin="lower",
                        extent=[0, 100, 0, 100],
                        cmap="YlOrRd", vmin=0, vmax=10)
        plt.colorbar(im, ax=ax, label="sample")
        # Mark hazards
        for h in f._hazards:
            if h.is_active(f.time):
                color = {"fire": "red", "flood": "blue",
                          "drought": "orange", "blight": "purple"}[h.kind]
                circle = plt.Circle((h.cx, h.cy), h.current_radius(f.time),
                                     fill=False, edgecolor=color,
                                     lw=2, ls="--")
                ax.add_patch(circle)
                ax.text(h.cx, h.cy, h.kind[0].upper(),
                        ha="center", va="center",
                        color=color, fontsize=12, fontweight="bold")
        ax.set_xlabel("x"); ax.set_ylabel("y")
        ax.set_title(f"t={t:.0f}  "
                      f"(active: {len(f.active_hazards())})")
        ax.set_aspect("equal")

    plt.suptitle("Brick 34 — Environmental Hazards "
                  "(fire, flood, drought, blight)",
                  fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
