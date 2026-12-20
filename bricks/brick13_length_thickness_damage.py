"""
brick13_length_thickness_damage.py
==================================
Brick 13 of the artificial mycelial network architecture.

Edge-level damage model following Fricker et al. §4.6 p11:

  "We chose to look at link breakage rather than node removal...
   the cord is the biologically relevant target for attack.
   Links were broken in order, assuming that the probability of
   breakage increased with length and decreased with the thickness
   of the link. That is long, thin links were broken before short,
   thick ones."

Mechanisms:
  - Breakage priority = length / conductance
  - Break edges in priority order until a target fraction of
    total conductance is gone
  - Metric: connected fraction = conductance of edges in root's
    connected component / total conductance

Damage targets EDGES (not agents).  Tree edges break by setting
tree[child_id] = None — the child subtree becomes disconnected.
Cross-edges break by removal from cross_edges + conductance.

Dependency: brick1..brick7, brick10, brick11, brick12.
"""

import numpy as np
import matplotlib.pyplot as plt
import copy
from brick1_hyphal_agent import NutrientField, HyphalAgent
from brick2_viability_regulator import ViabilityRegulator
from brick3_structural_memory import StructuralMemory
from brick4_branching_controller import Mycelium
from brick7_assembly_baseline import MyceliumForager
from brick10_adaptive_transport import AdaptiveMyceliumForager
from brick11_anastomosis import AnastomosisMyceliumForager
from brick12_pruning_recycling import PruningMyceliumForager


class EdgeDamageExperiment:
    """Edge-level damage experiment over any MyceliumForager variant."""

    def __init__(self, forager, field):
        self.forager = forager
        self.field = field
        self.last_broken = []

    # --------------------------------------------------------
    # Conductance accessors (with uniform fallback for Brick 5)
    # --------------------------------------------------------
    def edge_conductance(self, p, c):
        if hasattr(self.forager.transport, "edge_conductance"):
            return self.forager.transport.edge_conductance(p, c)
        return 1.0

    def total_conductance(self):
        if hasattr(self.forager.transport, "total_conductance"):
            return self.forager.transport.total_conductance()
        return float(len(list(self.forager.transport._edges())))

    # --------------------------------------------------------
    # Geometry / priority
    # --------------------------------------------------------
    def edge_length(self, p, c):
        live = {a.agent_id: a for a in self.forager.mycelium.agents}
        if p not in live or c not in live:
            return float("inf")
        return float(np.hypot(live[p].x - live[c].x, live[p].y - live[c].y))

    def breakage_priority(self, p, c):
        """Higher = breaks first.  Paper's rule: long, thin first."""
        w = self.edge_conductance(p, c)
        length = self.edge_length(p, c)
        return length / max(w, 1e-6)

    # --------------------------------------------------------
    # Connected component / fraction
    # --------------------------------------------------------
    def connected_component(self, root_id=0):
        adjacency = {}
        for p, c in self.forager.transport._edges():
            adjacency.setdefault(p, []).append(c)
            adjacency.setdefault(c, []).append(p)
        visited, stack = set(), [root_id]
        while stack:
            n = stack.pop()
            if n in visited:
                continue
            visited.add(n)
            for m in adjacency.get(n, []):
                if m not in visited:
                    stack.append(m)
        return visited

    def connected_fraction(self):
        total = self.total_conductance()
        if total == 0.0:
            return 0.0
        comp = self.connected_component()
        connected = 0.0
        for p, c in self.forager.transport._edges():
            if p in comp and c in comp:
                connected += self.edge_conductance(p, c)
        return connected / total

    # --------------------------------------------------------
    # Breakage
    # --------------------------------------------------------
    def break_edge(self, p, c):
        """Remove edge (p, c).  Tree edges set tree[child]=None;
        cross-edges removed from cross_edges.  Conductance always
        cleaned."""
        key = frozenset((p, c))
        if hasattr(self.forager.transport, "cross_edges"):
            self.forager.transport.cross_edges.discard(key)
        if hasattr(self.forager.transport, "conductance"):
            self.forager.transport.conductance.pop(key, None)
        tree = self.forager.mycelium.tree
        if c in tree and tree[c] == p:
            tree[c] = None
        elif p in tree and tree[p] == c:
            tree[p] = None

    def apply_damage(self, fraction):
        """Break edges in priority order until `fraction` of total
        conductance is gone.  Returns list of broken (p, c, priority, w)."""
        self.last_broken = []
        total = self.total_conductance()
        if total == 0.0 or fraction <= 0.0:
            return self.last_broken
        target = total * fraction

        edges = list(self.forager.transport._edges())
        edges_prioritized = [(p, c, self.breakage_priority(p, c))
                             for (p, c) in edges]
        edges_prioritized.sort(key=lambda x: -x[2])

        broken = 0.0
        for p, c, priority in edges_prioritized:
            if broken >= target:
                break
            w = self.edge_conductance(p, c)
            self.break_edge(p, c)
            broken += w
            self.last_broken.append((p, c, priority, w))
        return self.last_broken

    # --------------------------------------------------------
    # State snapshot / restore (for sweeps)
    # --------------------------------------------------------
    def _snapshot_graph(self):
        state = {"tree": dict(self.forager.mycelium.tree)}
        if hasattr(self.forager.transport, "cross_edges"):
            state["cross_edges"] = set(self.forager.transport.cross_edges)
        if hasattr(self.forager.transport, "conductance"):
            state["conductance"] = dict(self.forager.transport.conductance)
        return state

    def _restore_graph(self, state):
        self.forager.mycelium.tree = dict(state["tree"])
        if "cross_edges" in state:
            self.forager.transport.cross_edges = set(state["cross_edges"])
        if "conductance" in state:
            self.forager.transport.conductance = dict(state["conductance"])

    def make_uniform(self):
        """Replace all conductances with uniform weight (total / n_edges).
        Same total material, uniform distribution."""
        if not hasattr(self.forager.transport, "conductance"):
            return
        edges = list(self.forager.transport._edges())
        if not edges:
            return
        uniform_w = self.total_conductance() / len(edges)
        for p, c in edges:
            self.forager.transport.conductance[frozenset((p, c))] = uniform_w

    def damage_sweep(self, fractions):
        state = self._snapshot_graph()
        results = []
        for frac in fractions:
            self._restore_graph(state)
            self.apply_damage(frac)
            cf = self.connected_fraction()
            results.append((float(frac), cf))
        self._restore_graph(state)
        return results


# ============================================================
# Test helpers
# ============================================================

def _make_tree_agents(positions, parent_map):
    mems = []
    for i, (x, y) in enumerate(positions):
        ag = HyphalAgent(x, y, heading=0.0, speed=0.0, noise=0.0,
                         consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.5,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = parent_map.get(i)
        mem.generation = 0
        mems.append(mem)
    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {i: parent_map.get(i) for i in range(len(positions))}
    my.next_id = len(positions)
    my.population_history = [len(positions)]
    return my, mems


def _set_weights(tr, weights):
    """Assign conductance to edges: weights is {(p, c) sorted tuple: w}."""
    if not hasattr(tr, "conductance"):
        return
    for (p, c), w in weights.items():
        tr.conductance[frozenset((p, c))] = w


def _build_hub_hair_field():
    field = NutrientField(200, 200, initial=0.0)
    return field


def _build_hub_hair(weights_mode):
    """4 hubs × 5 hair.  Root 0.  Hub-hub edges length 10, hair length 50.
    weights_mode: 'weighted' (hub 5.0, hair 0.1) or 'uniform' (all equal)."""
    field = _build_hub_hair_field()
    positions = [(100, 100), (110, 100), (90, 100), (100, 110), (100, 90)]
    # hub 1..4, each with 5 hair at 50 units
    hair_positions = []
    hair_parents = []
    for hub_idx, (hx, hy) in enumerate(positions[1:], start=1):
        if hub_idx == 1:  # east
            offsets = [(50, 0), (35, 30), (35, -30), (0, 40), (0, -40)]
        elif hub_idx == 2:  # west
            offsets = [(-50, 0), (-35, 30), (-35, -30), (0, 40), (0, -40)]
        elif hub_idx == 3:  # north
            offsets = [(0, 50), (30, 35), (-30, 35), (40, 0), (-40, 0)]
        else:  # south
            offsets = [(0, -50), (30, -35), (-30, -35), (40, 0), (-40, 0)]
        for dx, dy in offsets:
            hair_positions.append((hx + dx, hy + dy))
            hair_parents.append(hub_idx)

    all_positions = positions + hair_positions
    parent_map = {0: None}
    for hub_idx in (1, 2, 3, 4):
        parent_map[hub_idx] = 0
    for i, p in enumerate(hair_parents, start=5):
        parent_map[i] = p

    my, mems = _make_tree_agents(all_positions, parent_map)

    # Use AnastomosisTransportLayer as base (no cross edges added here)
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    reinforcement=False
                                    if hasattr(AnastomosisTransportLayer,
                                               "reinforcement") else False,
                                    conductance_min=0.0,
                                    conductance_max=100.0)

    n_hair = len(hair_positions)
    total_hub = 4 * 5.0 if weights_mode == "weighted" else 4 * 5.0
    total_hair = n_hair * 0.1 if weights_mode == "weighted" else n_hair * 5.0
    total = total_hub + total_hair

    if weights_mode == "weighted":
        hub_w, hair_w = 5.0, 0.1
    else:
        # uniform: same total, spread across all 4 + n_hair edges
        uniform = (4 * 5.0 + n_hair * 0.1) / (4 + n_hair)
        hub_w = hair_w = uniform

    for h in (1, 2, 3, 4):
        tr.conductance[frozenset((0, h))] = hub_w
    for i in range(5, 5 + n_hair):
        p = parent_map[i]
        tr.conductance[frozenset((p, i))] = hair_w

    return my, tr


# ============================================================
# Validation Tests
# ============================================================

def test_connected_fraction_full():
    """Before damage, connected fraction is 1.0."""
    my, mems = _make_tree_agents(
        [(50, 50), (60, 50), (70, 50)], {0: None, 1: 0, 2: 1})
    tr = PruningMyceliumForager.__mro__  # placeholder — use forager directly
    # Build a minimal forager with just transport
    field = NutrientField(100, 100, initial=1.0)
    from brick12_pruning_recycling import PruningTransportLayer
    tr2 = PruningTransportLayer(my, anastomosis_radius=0.001,
                                 prune_patience=1000)
    for p, c in [(0, 1), (1, 2)]:
        tr2.conductance[frozenset((p, c))] = 1.0

    class _FakeForager:
        def __init__(self, mycelium, transport):
            self.mycelium = mycelium
            self.transport = transport

    forager = _FakeForager(my, tr2)
    exp = EdgeDamageExperiment(forager, field)
    cf = exp.connected_fraction()
    assert abs(cf - 1.0) < 1e-9, f"expected 1.0, got {cf}"
    print(f"  PASS full connectivity    CF={cf:.3f}")


def test_connected_fraction_tree_break():
    """Breaking a bridge drops connected fraction."""
    field = NutrientField(100, 100, initial=1.0)
    my, mems = _make_tree_agents(
        [(50, 50), (60, 50), (70, 50)], {0: None, 1: 0, 2: 1})
    from brick12_pruning_recycling import PruningTransportLayer
    tr = PruningTransportLayer(my, anastomosis_radius=0.001,
                                prune_patience=1000)
    tr.conductance[frozenset((0, 1))] = 1.0
    tr.conductance[frozenset((1, 2))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr), field)
    assert exp.connected_fraction() == 1.0
    exp.break_edge(0, 1)
    cf = exp.connected_fraction()
    assert cf < 0.5, f"CF should drop; got {cf}"
    print(f"  PASS tree break drops CF  1.0 -> {cf:.3f}")


def test_connected_fraction_loop_survives():
    """A loop provides an alternate path when one edge breaks."""
    field = NutrientField(100, 100, initial=1.0)
    # Triangle: 0-1, 0-2, 1-2
    my, mems = _make_tree_agents(
        [(50, 50), (60, 50), (50, 60)],
        {0: None, 1: 0, 2: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=100.0,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.cross_edges.add(frozenset((1, 2)))
    for k in [frozenset((0, 1)), frozenset((0, 2)), frozenset((1, 2))]:
        tr.conductance[k] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr), field)
    exp.break_edge(0, 1)   # break a bridge
    cf = exp.connected_fraction()
    # 0 still reaches 1 via 2 (through cross-edge 1-2)
    assert cf > 0.9, f"loop should protect CF; got {cf}"
    print(f"  PASS loop survives break  CF={cf:.3f} after 0-1 break")


def test_priority_by_length():
    """Longer edge (same conductance) has higher breakage priority."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50), (50, 150)],
        {0: None, 1: 0, 2: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 1.0
    tr.conductance[frozenset((0, 2))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(200, 200))
    p_short = exp.breakage_priority(0, 1)   # length 10
    p_long = exp.breakage_priority(0, 2)    # length 100
    assert p_long > p_short, \
        f"long {p_long} not > short {p_short}"
    print(f"  PASS priority by length   short={p_short:.1f} "
          f"long={p_long:.1f}")


def test_priority_by_conductance():
    """Thinner edge (same length) has higher breakage priority."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50), (50, 60)],
        {0: None, 1: 0, 2: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 5.0   # thick
    tr.conductance[frozenset((0, 2))] = 0.5   # thin

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(200, 200))
    p_thick = exp.breakage_priority(0, 1)
    p_thin = exp.breakage_priority(0, 2)
    assert p_thin > p_thick, \
        f"thin {p_thin} not > thick {p_thick}"
    print(f"  PASS priority by cond     thick={p_thick:.1f} "
          f"thin={p_thin:.1f}")


def test_damage_order():
    """Verify highest-priority edge breaks first."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50), (50, 150)],
        {0: None, 1: 0, 2: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 1.0   # short
    tr.conductance[frozenset((0, 2))] = 1.0   # long

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(200, 200))
    broken = exp.apply_damage(0.4)   # target 0.8 -> must break 1 edge
    assert len(broken) == 1
    p, c, priority, w = broken[0]
    assert (p, c) == (0, 2), f"long edge should break first; got {(p, c)}"
    print(f"  PASS damage order         broke {(p, c)} (priority {priority:.0f})")


def test_damage_fraction_amount():
    """30% damage removes ~30% of total conductance."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50), (50, 60), (60, 60), (70, 50)],
        {0: None, 1: 0, 2: 0, 3: 1, 4: 1})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    for p, c in [(0, 1), (0, 2), (1, 3), (1, 4)]:
        tr.conductance[frozenset((p, c))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(200, 200))
    total_before = exp.total_conductance()
    exp.apply_damage(0.30)
    total_after = exp.total_conductance()
    broken_frac = (total_before - total_after) / total_before
    assert 0.25 <= broken_frac <= 0.65, \
        f"broken fraction {broken_frac:.2f} out of range"
    print(f"  PASS damage fraction      broken={broken_frac:.2f} (target 0.30)")


def test_weighted_beats_uniform():
    """The paper's key result: weighted beats uniform on same topology."""
    my_w, tr_w = _build_hub_hair("weighted")
    my_u, tr_u = _build_hub_hair("uniform")

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    field = _build_hub_hair_field()
    exp_w = EdgeDamageExperiment(_Fake(my_w, tr_w), field)
    exp_u = EdgeDamageExperiment(_Fake(my_u, tr_u), field)

    exp_w.apply_damage(0.30)
    exp_u.apply_damage(0.30)

    cf_w = exp_w.connected_fraction()
    cf_u = exp_u.connected_fraction()

    assert cf_w > cf_u, \
        f"weighted {cf_w:.3f} not > uniform {cf_u:.3f}"
    print(f"  PASS weighted beats unif  CF weighted={cf_w:.3f} "
          f"> uniform={cf_u:.3f}")


def test_loops_help():
    """Breaking the same edge, loop graph retains more CF than tree."""
    field = NutrientField(200, 200, initial=1.0)

    def build(with_loop):
        my, mems = _make_tree_agents(
            [(50, 50), (60, 50), (50, 60), (60, 60)],
            {0: None, 1: 0, 2: 0, 3: 1})
        # base edges: 0-1, 0-2, 1-3 (tree)
        # loop variant adds: 2-3 (cross) and 1-2 (cross)
        from brick11_anastomosis import AnastomosisTransportLayer
        tr = AnastomosisTransportLayer(my, anastomosis_radius=100.0,
                                        conductance_min=0.0,
                                        conductance_max=100.0)
        if with_loop:
            tr.cross_edges.add(frozenset((2, 3)))
            tr.cross_edges.add(frozenset((1, 2)))
            base_edges = [(0, 1), (0, 2), (1, 3), (2, 3), (1, 2)]
            w = 4.0 / len(base_edges)   # 0.8 each, total 4.0
        else:
            base_edges = [(0, 1), (0, 2), (1, 3)]
            w = 4.0 / len(base_edges)   # 1.333 each, total 4.0
        for p, c in base_edges:
            tr.conductance[frozenset((p, c))] = w
        return my, tr

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    my_t, tr_t = build(with_loop=False)
    my_l, tr_l = build(with_loop=True)
    exp_t = EdgeDamageExperiment(_Fake(my_t, tr_t), field)
    exp_l = EdgeDamageExperiment(_Fake(my_l, tr_l), field)

    # Break the same edge (0-1) in both
    exp_t.break_edge(0, 1)
    exp_l.break_edge(0, 1)

    cf_t = exp_t.connected_fraction()
    cf_l = exp_l.connected_fraction()
    assert cf_l > cf_t + 0.1, \
        f"loops didn't help: tree={cf_t:.3f}, loop={cf_l:.3f}"
    print(f"  PASS loops help resilience tree={cf_t:.3f} "
          f"< loop={cf_l:.3f}")


def test_no_damage_no_effect():
    """0% damage leaves CF = 1.0."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50)], {0: None, 1: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(100, 100))
    assert exp.connected_fraction() == 1.0
    exp.apply_damage(0.0)
    assert exp.connected_fraction() == 1.0
    print("  PASS no damage no effect  CF=1.0")


def test_100_percent_kills():
    """100% damage breaks all edges, CF = 0."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50), (50, 60)], {0: None, 1: 0, 2: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 1.0
    tr.conductance[frozenset((0, 2))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(100, 100))
    exp.apply_damage(1.0)
    cf = exp.connected_fraction()
    assert cf == 0.0, f"expected 0.0, got {cf}"
    print(f"  PASS 100% damage kills    CF={cf:.3f}")


def test_damage_sweep_reversible():
    """damage_sweep restores the graph after each point."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50), (50, 60)], {0: None, 1: 0, 2: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 1.0
    tr.conductance[frozenset((0, 2))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(100, 100))
    fractions = [0.0, 0.3, 0.6, 0.9]
    curves = exp.damage_sweep(fractions)
    # after sweep, graph should be intact
    assert abs(exp.connected_fraction() - 1.0) < 1e-9, \
        "sweep did not restore graph"
    assert len(curves) == 4
    # CF should be non-increasing in damage fraction
    cfs = [cf for _, cf in curves]
    for i in range(1, len(cfs)):
        assert cfs[i] <= cfs[i - 1] + 1e-9, \
            f"CF not monotone: {cfs}"
    print(f"  PASS sweep reversible     CFs={[round(c, 2) for c in cfs]}")


def test_interface_compatible():
    """EdgeDamageExperiment exposes expected methods."""
    my, _ = _make_tree_agents(
        [(50, 50), (60, 50)], {0: None, 1: 0})
    from brick11_anastomosis import AnastomosisTransportLayer
    tr = AnastomosisTransportLayer(my, anastomosis_radius=0.001,
                                    conductance_min=0.0,
                                    conductance_max=100.0)
    tr.conductance[frozenset((0, 1))] = 1.0

    class _Fake:
        def __init__(self, my, tr):
            self.mycelium = my
            self.transport = tr

    exp = EdgeDamageExperiment(_Fake(my, tr),
                                NutrientField(100, 100))
    for m in ("connected_fraction", "connected_component",
              "apply_damage", "damage_sweep", "breakage_priority",
              "break_edge", "total_conductance", "make_uniform"):
        assert hasattr(exp, m) and callable(getattr(exp, m)), f"missing {m}"
    print("  PASS interface compatible")


def test_full_stack_chemotaxis():
    """Bricks 1-13 stack still chemotaxes (edge damage not applied)."""
    np.random.seed(0)
    field = NutrientField(100, 100, initial=0.0)
    field.add_gaussian(80, 50, amplitude=10.0, sigma=15.0)
    forager = PruningMyceliumForager(
        field, x=20, y=50, branch_prob=0.0,
        transport_kwargs={"anastomosis_radius": 10.0,
                          "prune_patience": 50})
    for _ in range(200):
        forager.step(field)
    pos = forager.positions()
    assert len(pos) >= 1 and pos[0, 0] > 40
    print(f"  PASS chemotaxis intact    x={pos[0, 0]:.1f}")


def test_determinism():
    """Same seed → identical connected fraction after same damage."""
    def run(seed):
        np.random.seed(seed)
        field = NutrientField(100, 100, initial=0.0)
        field.add_gaussian(50, 50, amplitude=20.0, sigma=15.0)
        forager = PruningMyceliumForager(
            field, x=50, y=50, branch_prob=0.06, bias_threshold=0.15,
            max_population=40,
            transport_kwargs={
                "anastomosis_radius": 15.0,
                "form_anastomosis_every": 3,
                "prune_patience": 20,
                "reinforce_rate": 1.0,
                "decay_rate": 0.03,
                "flux_threshold": 0.005,
            })
        for _ in range(200):
            forager.step(field)
        exp = EdgeDamageExperiment(forager, field)
        exp.apply_damage(0.3)
        return exp.connected_fraction()
    cf1 = run(0)
    cf2 = run(0)
    assert abs(cf1 - cf2) < 1e-9, f"nondeterministic: {cf1} vs {cf2}"
    print(f"  PASS determinism          CF={cf1:.3f}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 13 — Length-Thickness Damage Validation")
    print("=" * 72)
    test_connected_fraction_full()
    test_connected_fraction_tree_break()
    test_connected_fraction_loop_survives()
    test_priority_by_length()
    test_priority_by_conductance()
    test_damage_order()
    test_damage_fraction_amount()
    test_weighted_beats_uniform()
    test_loops_help()
    test_no_damage_no_effect()
    test_100_percent_kills()
    test_damage_sweep_reversible()
    test_interface_compatible()
    test_full_stack_chemotaxis()
    test_determinism()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def _draw_edges(ax, forager, broken_edges=None, ghost=False):
    """Draw graph with edges; broken edges drawn red-dashed."""
    live = {a.agent_id: a for a in forager.mycelium.agents}
    broken_keys = set()
    if broken_edges:
        for ev in broken_edges:
            p, c = ev[0], ev[1]
            broken_keys.add(frozenset((p, c)))

    # Draw broken edges first (using any surviving positions)
    for key in broken_keys:
        u, v = tuple(key)
        if u in live and v in live:
            pu, pv = live[u], live[v]
            ax.plot([pu.x, pv.x], [pu.y, pv.y],
                    color="red", lw=0.5, ls="--", alpha=0.4, zorder=1)

    # Draw surviving edges
    for p, c in forager.transport._edges():
        if p not in live or c not in live:
            continue
        pu, pv = live[p], live[c]
        key = frozenset((p, c))
        is_cross = (hasattr(forager.transport, "cross_edges")
                    and key in forager.transport.cross_edges)
        color = "darkorange" if is_cross else "steelblue"
        w = (forager.transport.edge_conductance(p, c)
             if hasattr(forager.transport, "edge_conductance") else 1.0)
        lw = 0.4 + 0.6 * min(w, 4.0)
        ax.plot([pu.x, pv.x], [pu.y, pv.y], color=color, lw=lw,
                alpha=0.7, zorder=3)


def demo():
    """Replicate Fricker Fig 4.6: weighted vs uniform vs tree-only.
    Same field, same seed, same damage fraction."""
    np.random.seed(42)
    base_field = NutrientField(100, 100, initial=0.0)
    base_field.add_gaussian(60, 60, amplitude=25.0, sigma=14.0)
    base_field.add_gaussian(30, 30, amplitude=8.0, sigma=8.0)
    base_field.add_gaussian(85, 25, amplitude=6.0, sigma=6.0)

    # --- run weighted colony ---
    field_w = copy.deepcopy(base_field)
    np.random.seed(7)
    forager_w = PruningMyceliumForager(
        field_w, x=20, y=40, branch_prob=0.06, bias_threshold=0.20,
        max_population=60,
        transport_kwargs={
            "anastomosis_radius": 15.0,
            "form_anastomosis_every": 3,
            "reinforce_rate": 1.0, "decay_rate": 0.03,
            "flux_threshold": 0.005,
            "prune_patience": 20,
        })
    for _ in range(350):
        forager_w.step(field_w)

    exp_w = EdgeDamageExperiment(forager_w, field_w)
    weighted_state = exp_w._snapshot_graph()

    # --- weighted sweep ---
    fractions = np.linspace(0.0, 0.85, 10)
    weighted_curves = exp_w.damage_sweep(fractions)

    # --- uniform shadow sweep (same topology, uniform weights) ---
    exp_w._restore_graph(weighted_state)
    exp_w.make_uniform()
    uniform_curves = exp_w.damage_sweep(fractions)

    # --- tree-only variant (no anastomosis, no pruning) ---
    exp_w._restore_graph(weighted_state)
    field_t = copy.deepcopy(base_field)
    np.random.seed(7)
    forager_t = AdaptiveMyceliumForager(
        field_t, x=20, y=40, branch_prob=0.06, bias_threshold=0.20,
        max_population=60,
        transport_kwargs={
            "reinforce_rate": 1.0, "decay_rate": 0.03,
            "flux_threshold": 0.005,
        })
    for _ in range(350):
        forager_t.step(field_t)
    exp_t = EdgeDamageExperiment(forager_t, field_t)
    tree_curves = exp_t.damage_sweep(fractions)

    # --- visualization ---
    fig, axes = plt.subplots(1, 3, figsize=(18, 6))

    # Panel A: CF vs damage fraction (the Fig 4.6 replication)
    ax = axes[0]
    for label, curves, color in [
        ("weighted (Bricks 10–12)", weighted_curves, "darkorange"),
        ("uniform shadow", uniform_curves, "steelblue"),
        ("tree-only (Brick 10)", tree_curves, "firebrick"),
    ]:
        xs = [c[0] for c in curves]
        ys = [c[1] for c in curves]
        ax.plot(xs, ys, "o-", color=color, lw=2, label=label)
    ax.set_xlabel("fraction of material broken")
    ax.set_ylabel("connected fraction")
    ax.set_title("Resilience vs damage\n(Fricker et al. Fig 4.6 analog)")
    ax.legend(fontsize=8); ax.grid(alpha=0.3)
    ax.set_ylim(-0.02, 1.05)

    # Panel B: weighted graph after 30% damage
    ax2 = axes[1]
    ax2.imshow(field_w.grid.T, origin="lower",
               extent=[0, field_w.width, 0, field_w.height],
               cmap="YlGn", alpha=0.35)
    exp_w._restore_graph(weighted_state)
    exp_w.apply_damage(0.30)
    broken = list(exp_w.last_broken)
    _draw_edges(ax2, forager_w, broken_edges=broken)
    pos = forager_w.positions()
    if len(pos):
        ax2.scatter(pos[:, 0], pos[:, 1],
                    c="steelblue", s=20, edgecolors="k",
                    linewidths=0.3, zorder=5)
    cf_w30 = exp_w.connected_fraction()
    ax2.set_title(f"Weighted after 30% damage\n"
                  f"CF={cf_w30:.2f}  (red dashed = broken)")
    ax2.set_xlim(0, 100); ax2.set_ylim(0, 100); ax2.set_aspect("equal")

    # Panel C: uniform shadow after 30% damage
    ax3 = axes[2]
    ax3.imshow(field_w.grid.T, origin="lower",
               extent=[0, field_w.width, 0, field_w.height],
               cmap="YlGn", alpha=0.35)
    exp_w._restore_graph(weighted_state)
    exp_w.make_uniform()
    exp_w.apply_damage(0.30)
    broken_u = list(exp_w.last_broken)
    _draw_edges(ax3, forager_w, broken_edges=broken_u)
    if len(pos):
        ax3.scatter(pos[:, 0], pos[:, 1],
                    c="steelblue", s=20, edgecolors="k",
                    linewidths=0.3, zorder=5)
    cf_u30 = exp_w.connected_fraction()
    ax3.set_title(f"Uniform shadow after 30% damage\n"
                  f"CF={cf_u30:.2f}  (same topology, uniform weights)")
    ax3.set_xlim(0, 100); ax3.set_ylim(0, 100); ax3.set_aspect("equal")

    plt.suptitle(
        f"Brick 13 — Length-thickness damage  "
        f"(weighted CF={cf_w30:.2f} vs uniform CF={cf_u30:.2f})",
        fontsize=13)
    plt.tight_layout(); plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
