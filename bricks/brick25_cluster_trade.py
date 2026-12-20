"""
brick25_cluster_trade.py
========================
Brick 25 — Cluster-level trade.

Extends Brick 17/20 with cluster attribution.  When a cluster member
proposes a trade, the ledger records the CLUSTER ID as proposer.
Trust accumulates for the cluster (via Brick 24's attribution),
and pricing uses cluster trust.

  Cluster {E0, E1} — E0 honest, E1 liar:
    → cluster_0's trust drops (Brick 24 guilt-by-association)
    → cluster_0's trade rate rises (Brick 20 pricing with lower trust)
    → cluster_0's members pay more for the same trade

  Individual endpoint E2 (no cluster):
    → trade behaves identically to Brick 20 (no regression)

Dependency: brick14, brick16, brick17, brick20, brick23, brick24.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import Species
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint,
)
from brick17_resource_exchange import TradeLedger, TradingEndpoint
from brick20_trust_gated_trade import PricingLedger, TrustTradingEndpoint
from brick23_equipotential_clusters import EquipotentialSubstrate
from brick24_cluster_signal_attribution import ClusterAwareEndpoint


# ============================================================
# Brick 25: ClusterAwareTradingEndpoint
# ============================================================

class ClusterAwareTradingEndpoint(TrustTradingEndpoint):
    """TrustTradingEndpoint (Brick 20) + cluster-level attribution
    (Brick 24).  Proposals register with cluster_id as proposer;
    trust is looked up per cluster; settlement uses the endpoint
    that registered the proposal as payer.
    """

    def __init__(self, *args, cluster_provider=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cluster_provider = cluster_provider

    # --------------------------------------------------------
    # Cluster ID
    # --------------------------------------------------------
    def cluster_id(self):
        if self.cluster_provider is None:
            return self.id
        clusters = self.cluster_provider.find_clusters()
        for root, members in clusters.items():
            if all(r in members for r in self.roots):
                return f"cluster_{min(members)}"
        return self.id

    def is_in_cluster(self):
        return self.cluster_id() != self.id

    # --------------------------------------------------------
    # Emission: use cluster_id as sender for all channels
    # --------------------------------------------------------
    def emit(self, field, channel, amount):
        if channel.startswith("trade:"):
            return self._emit_trade(field, channel, amount)
        if not hasattr(field, "add_from"):
            return super().emit(field, channel, amount)
        if amount <= 0:
            return True
        cost_per_unit = self.species.emission_cost.get(channel, 0.5)
        total_cost = amount * cost_per_unit
        if total_cost > self.carbon_reserve:
            return False
        self.carbon_reserve -= total_cost
        sender_id = self.cluster_id()
        per_root = amount / len(self.roots)
        for r in self.roots:
            field.add_from(sender_id, r, channel, per_root)
        self.emitted_history.append((channel, amount, total_cost))
        return True

    def _emit_trade(self, field, channel, amount):
        if amount <= 0:
            return True
        cost = amount * self.trade_cost_per_unit
        if cost > self.carbon_reserve:
            return False
        self.carbon_reserve -= cost
        sender_id = self.cluster_id()
        per_root = amount / len(self.roots)
        for r in self.roots:
            if hasattr(field, "add_from"):
                field.add_from(sender_id, r, channel, per_root)
            else:
                field.add(r, channel, per_root)
        self.emitted_history.append((channel, amount, cost))
        return True

    # --------------------------------------------------------
    # Proposal: register under cluster_id
    # --------------------------------------------------------
    def propose_trade(self, field, ledger, want_resource, amount, step,
                       expires_in=50):
        give_resource = self.species.preferred_trade[0]
        channel = f"trade:{give_resource}:for:{want_resource}"
        if not self.emit(field, channel, amount):
            return None
        sender_id = self.cluster_id()
        # Ensure ledger can resolve sender_id -> self (for settlement)
        ledger.endpoints[sender_id] = self
        pid = ledger.register_proposal(
            sender_id, give_resource, want_resource, amount, step, expires_in)
        self.trades_proposed += 1
        return pid


# ============================================================
# Test helpers
# ============================================================

def _make_substrate(n, strong_edges, weak_w=1.0, strong_w=5.0):
    from brick1_hyphal_agent import HyphalAgent, NutrientField
    from brick2_viability_regulator import ViabilityRegulator
    from brick3_structural_memory import StructuralMemory
    from brick4_branching_controller import Mycelium
    from brick11_anastomosis import AnastomosisTransportLayer

    field = NutrientField(200, 200, initial=1.0)
    mems = []
    for i in range(n):
        ag = HyphalAgent(20 + 30 * i, 50, heading=0.0, speed=0.0,
                         noise=0.0, consumption_rate=0.0)
        reg = ViabilityRegulator(ag, initial_energy=0.5,
                                 initial_integrity=1.0)
        mem = StructuralMemory(reg)
        mem.agent_id = i
        mem.parent_id = None if i == 0 else i - 1
        mem.generation = i
        mems.append(mem)

    my = Mycelium(mems[0], branch_prob=0.0, bias_threshold=float("inf"))
    my.agents = mems
    my.tree = {i: (None if i == 0 else i - 1) for i in range(n)}
    my.next_id = n
    my.population_history = [n]

    tr = AnastomosisTransportLayer(
        my, anastomosis_radius=0.001,
        conductance_min=0.0, conductance_max=100.0,
        diffusion_rate=0.5, loss=0.0, max_per_step=0.5,
        enable_stress_signal=False)

    strong_set = {frozenset(e) for e in strong_edges}
    for p, c in tr._edges():
        key = frozenset((p, c))
        tr.conductance[key] = (strong_w if key in strong_set else weak_w)

    class _Forager:
        def __init__(self, mycelium, transport):
            self.mycelium = mycelium
            self.transport = transport
        def step(self, field, dt=1.0):
            pass

    return _Forager(my, tr), my, tr, field


def _species(name):
    return Species(
        name=name,
        defense_sensitivity={"herbivory": 1.0, "trade:carbon:for:nitrogen": 1.0},
        emission_cost={"herbivory": 0.1, "trade:carbon:for:nitrogen": 0.05},
        preferred_trade=("carbon", "nitrogen"),
        defense_threshold=0.99,
        defense_decay=0.0,
    )


def _setup_cluster_trade_scenario(n_tomato=2, trust_cluster=None):
    """Cluster {0, 1} (tomatoes); E2 at root 2 isolated (bean).
    A = E0 (proposer, has carbon). B = E2 (acceptor, has nitrogen).
    """
    forager, my, tr, _ = _make_substrate(
        n=3, strong_edges=[(0, 1)])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    ledger = PricingLedger(fee_rate=0.05, rate_penalty=1.0, min_trust=0.3)

    A = ClusterAwareTradingEndpoint(
        "A", [0], _species("tomato"),
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel(),
        cluster_provider=equip)
    C = ClusterAwareTradingEndpoint(
        "C", [1], _species("tomato"),
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel(),
        cluster_provider=equip)
    B = ClusterAwareTradingEndpoint(
        "B", [2], _species("bean"),
        carbon_reserve=0.0, nitrogen_reserve=10.0,
        trust_model=TrustModel(),
        cluster_provider=equip)

    for ep in (A, C, B):
        ep.attach(forager)
    for ep in (A, C, B):
        ledger.register_endpoint(ep)

    if trust_cluster is not None:
        B.trust_model.trust_scores[
            ("cluster_0", "trade:carbon:for:nitrogen")] = trust_cluster

    return forager, sfield, ledger, equip, A, C, B


# ============================================================
# Validation Tests
# ============================================================

def test_cluster_proposal_registered():
    """A's proposal is registered with cluster_0 as proposer."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario()
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    assert pid is not None
    p = ledger.proposals[pid]
    assert p["proposer"] == "cluster_0", f"got {p['proposer']}"
    print(f"  PASS proposal registered  proposer={p['proposer']}")


def test_ledger_resolves_cluster_for_settlement():
    """Ledger's endpoints dict maps cluster_0 to A after propose."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario()
    A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    assert "cluster_0" in ledger.endpoints
    assert ledger.endpoints["cluster_0"] is A
    print(f"  PASS ledger resolves      cluster_0 -> A")


def test_cluster_trust_used_in_pricing():
    """B's trust in cluster_0 determines rate."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
        trust_cluster=0.5)
    A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, reason = B.accept_trade(sfield, ledger, 0, step=15)
    assert ok, f"trade failed: {reason}"
    # rate = 1 + (1-0.5) = 1.5
    assert abs(ledger.rate_history["cluster_0"][0] - 1.5) < 1e-9, \
        f"rate={ledger.rate_history['cluster_0'][0]}"
    print(f"  PASS trust in pricing     rate={ledger.rate_history['cluster_0'][0]:.2f}")


def test_cluster_trade_executes():
    """Full trade works: A gives 5 carbon, gets 5/1.5=3.33 nitrogen."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
        trust_cluster=0.5)
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, reason = B.accept_trade(sfield, ledger, pid, step=15)
    assert ok, f"trade failed: {reason}"
    # A: carbon 10 -> 5 - 0.25 (emit cost) = 4.75
    assert abs(A.carbon_reserve - 4.75) < 1e-6, f"A C={A.carbon_reserve}"
    # A: nitrogen 0 -> 3.33 - 5% fee = 3.17
    assert abs(A.nitrogen_reserve - 3.1667) < 1e-2, f"A N={A.nitrogen_reserve}"
    print(f"  PASS trade executes       A: C={A.carbon_reserve:.2f} N={A.nitrogen_reserve:.2f}")


def test_high_trust_better_rate():
    """cluster trust 0.9 -> rate 1.1."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
        trust_cluster=0.9)
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, _ = B.accept_trade(sfield, ledger, pid, step=15)
    assert ok
    rate = ledger.rate_history["cluster_0"][0]
    assert abs(rate - 1.1) < 1e-9
    print(f"  PASS high trust rate     {rate:.2f}")


def test_low_trust_punitive_rate():
    """cluster trust 0.4 -> rate 1.6."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
        trust_cluster=0.4)
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, _ = B.accept_trade(sfield, ledger, pid, step=15)
    assert ok
    rate = ledger.rate_history["cluster_0"][0]
    assert abs(rate - 1.6) < 1e-9
    print(f"  PASS low trust rate      {rate:.2f}")


def test_untrusted_cluster_rejected():
    """cluster trust below min_trust -> trade rejected."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
        trust_cluster=0.2)
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, reason = B.accept_trade(sfield, ledger, pid, step=15)
    assert not ok and reason == "untrusted", f"got {reason}"
    print(f"  PASS untrusted rejected  reason={reason}")


def test_guilt_by_association_affects_price():
    """A liar in the cluster makes the whole cluster pay higher rate.

    Set up two scenarios:
    - Pure-honest cluster: B's trust in cluster_0 = 0.9
    - Mixed cluster (with liar): B's trust in cluster_0 = 0.5
    Run identical trade. Compare effective amounts.
    """
    def run_trade(trust_value):
        forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
            trust_cluster=trust_value)
        pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
        for _ in range(15):
            sfield.step(dt=1.0)
        ok, _ = B.accept_trade(sfield, ledger, pid, step=15)
        assert ok
        return A.nitrogen_reserve, ledger.rate_history["cluster_0"][0]

    n_honest, r_honest = run_trade(0.9)   # pure-honest cluster
    n_mixed, r_mixed = run_trade(0.5)     # cluster with one liar

    assert n_honest > n_mixed + 1.0, \
        f"honest got {n_honest:.2f}, mixed got {n_mixed:.2f}"
    assert r_mixed > r_honest, \
        f"mixed rate {r_mixed:.2f} not > honest {r_honest:.2f}"
    print(f"  PASS guilt affects price  honest N={n_honest:.2f} "
          f"(rate {r_honest:.2f}) vs mixed N={n_mixed:.2f} "
          f"(rate {r_mixed:.2f})")


def test_isolated_endpoint_unchanged():
    """Isolated endpoint (no cluster) proposes with self.id as proposer."""
    forager, my, tr, _ = _make_substrate(n=3, strong_edges=[])
    equip = EquipotentialSubstrate(forager, conductance_threshold=3.0)
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    ledger = PricingLedger()

    A = ClusterAwareTradingEndpoint(
        "A", [0], _species("tomato"),
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel(),
        cluster_provider=equip)
    B = ClusterAwareTradingEndpoint(
        "B", [2], _species("bean"),
        carbon_reserve=0.0, nitrogen_reserve=10.0,
        trust_model=TrustModel(),
        cluster_provider=equip)
    A.attach(forager); B.attach(forager)
    ledger.register_endpoint(A); ledger.register_endpoint(B)
    B.trust_model.trust_scores[("A", "trade:carbon:for:nitrogen")] = 0.9

    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    p = ledger.proposals[pid]
    assert p["proposer"] == "A", f"isolated proposer={p['proposer']}"
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, _ = B.accept_trade(sfield, ledger, pid, step=15)
    assert ok
    assert ledger.rate_history["A"][0] == 1.1
    print(f"  PASS isolated proposer   proposer=A, rate={ledger.rate_history['A'][0]:.2f}")


def test_no_provider_fallback():
    """No cluster_provider -> behaves like Brick 20."""
    forager, my, tr, _ = _make_substrate(n=2, strong_edges=[(0, 1)])
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    ledger = PricingLedger()
    A = ClusterAwareTradingEndpoint(
        "A", [0], _species("tomato"),
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel(),
        cluster_provider=None)
    B = ClusterAwareTradingEndpoint(
        "B", [1], _species("bean"),
        carbon_reserve=0.0, nitrogen_reserve=10.0,
        trust_model=TrustModel(),
        cluster_provider=None)
    A.attach(forager); B.attach(forager)
    ledger.register_endpoint(A); ledger.register_endpoint(B)
    B.trust_model.trust_scores[("A", "trade:carbon:for:nitrogen")] = 0.5
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    p = ledger.proposals[pid]
    assert p["proposer"] == "A"
    print(f"  PASS no provider fallback  proposer=A")


def test_backward_compat_brick20():
    """TrustTradingEndpoint (Brick 20) with ClusterAwareTradingEndpoint
    acceptor still works — mixed use case."""
    forager, my, tr, _ = _make_substrate(n=2, strong_edges=[])
    sfield = ProvenanceSignalField(
        forager, diffusion_rate=0.5, default_decay=0.0)
    ledger = PricingLedger()
    A = TrustTradingEndpoint(
        "A", [0], _species("tomato"),
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel())
    B = TrustTradingEndpoint(
        "B", [1], _species("bean"),
        carbon_reserve=0.0, nitrogen_reserve=10.0,
        trust_model=TrustModel())
    A.attach(forager); B.attach(forager)
    ledger.register_endpoint(A); ledger.register_endpoint(B)
    B.trust_model.trust_scores[("A", "trade:carbon:for:nitrogen")] = 0.9
    pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        sfield.step(dt=1.0)
    ok, _ = B.accept_trade(sfield, ledger, pid, step=15)
    assert ok
    assert ledger.rate_history["A"][0] == 1.1
    print(f"  PASS backward compat     Brick 20 unchanged")


def test_two_cluster_members_both_can_propose():
    """A and C (both cluster_0) can both propose; both register cluster_0."""
    forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario()
    pid_a = A.propose_trade(sfield, ledger, "nitrogen", 3.0, step=0)
    pid_c = C.propose_trade(sfield, ledger, "nitrogen", 4.0, step=0)
    assert ledger.proposals[pid_a]["proposer"] == "cluster_0"
    assert ledger.proposals[pid_c]["proposer"] == "cluster_0"
    # ledger endpoints still points to whichever registered last (C)
    assert ledger.endpoints["cluster_0"] is C
    print(f"  PASS both can propose    pids={pid_a}, {pid_c}, "
          f"endpoint=cluster_0 -> {ledger.endpoints['cluster_0'].id}")


def test_determinism():
    """Same setup + sequence -> identical outcome."""
    def run():
        forager, sfield, ledger, equip, A, C, B = _setup_cluster_trade_scenario(
            trust_cluster=0.5)
        pid = A.propose_trade(sfield, ledger, "nitrogen", 5.0, step=0)
        for _ in range(15):
            sfield.step(dt=1.0)
        ok, _ = B.accept_trade(sfield, ledger, pid, step=15)
        return (ok, round(A.carbon_reserve, 6),
                round(A.nitrogen_reserve, 6),
                round(ledger.rate_history["cluster_0"][0], 6))
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    """Expected methods present."""
    ep = ClusterAwareTradingEndpoint(
        "E", [0], _species("tomato"), cluster_provider=None)
    for m in ("cluster_id", "is_in_cluster", "propose_trade", "emit",
              "accept_trade", "evaluate_trades"):
        assert hasattr(ep, m) and callable(getattr(ep, m))
    assert isinstance(ep, TrustTradingEndpoint)
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 25 — Cluster-Level Trade Validation")
    print("=" * 72)
    test_cluster_proposal_registered()
    test_ledger_resolves_cluster_for_settlement()
    test_cluster_trust_used_in_pricing()
    test_cluster_trade_executes()
    test_high_trust_better_rate()
    test_low_trust_punitive_rate()
    test_untrusted_cluster_rejected()
    test_guilt_by_association_affects_price()
    test_isolated_endpoint_unchanged()
    test_no_provider_fallback()
    test_backward_compat_brick20()
    test_two_cluster_members_both_can_propose()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Two panels:
    Left:  rate vs cluster trust (Brick 20's pricing applied to clusters)
    Right: guilt-by-association price comparison (honest vs mixed cluster)
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: rate vs cluster trust
    ax = axes[0]
    trusts = np.linspace(0.3, 1.0, 50)
    for penalty, color in [(0.5, "steelblue"), (1.0, "darkorange"),
                            (1.5, "firebrick")]:
        rates = 1.0 + (1.0 - trusts) * penalty
        ax.plot(trusts, rates, lw=2, color=color,
                label=f"penalty={penalty}")
    ax.axvline(0.3, color="red", ls="--", alpha=0.4,
               label="min_trust (0.3)")
    ax.set_xlabel("receiver's trust in cluster")
    ax.set_ylabel("effective rate for proposer")
    ax.set_title("Brick 20 pricing applied to cluster trust\n"
                 "(low cluster trust -> punitive rate)")
    ax.legend(fontsize=9); ax.grid(alpha=0.3)

    # Panel 2: guilt-by-association price comparison
    ax2 = axes[1]
    labels = ["pure-honest\ncluster\n(trust 0.9)",
              "mixed\ncluster\n(trust 0.5)",
              "distrusted\ncluster\n(trust 0.4)"]
    trust_vals = [0.9, 0.5, 0.4]
    rates = [1.0 + (1.0 - t) * 1.0 for t in trust_vals]
    amounts = [5.0 / r for r in rates]

    x = np.arange(len(labels))
    w = 0.35
    b1 = ax2.bar(x - w / 2, rates, w, label="effective rate",
                  color="steelblue", edgecolor="k")
    b2 = ax2.bar(x + w / 2, amounts, w, label="nitrogen received",
                  color="seagreen", edgecolor="k")
    ax2.set_xticks(x); ax2.set_xticklabels(labels)
    ax2.set_ylabel("value")
    ax2.set_title("Same 5-carbon proposal, different cluster trust\n"
                  "(guilt by association affects price)")
    for bar, val in zip(b1, rates):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.03,
                 f"{val:.2f}", ha="center", fontsize=9)
    for bar, val in zip(b2, amounts):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.03,
                 f"{val:.2f}", ha="center", fontsize=9)
    ax2.legend(fontsize=9); ax2.grid(alpha=0.3, axis="y")

    plt.suptitle("Brick 25 — Cluster-Level Trade "
                 "(reputation affects price)", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
