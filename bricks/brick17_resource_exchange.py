"""
brick17_resource_exchange.py
============================
Brick 17 of the artificial mycelial network architecture.

Turns signaling into trade.  Three couplings keep it honest:

  1. Channel-encoded terms
       channel = "trade:{give}:for:{want}"   magnitude = amount
       Trade IS a signal.  Trust tracks per-trade-terms.

  2. Trust-gated acceptance
       TrustAwareEndpoint.evaluate_trades filters by min_trust
       on the trade channel.  Trust observed on every poll.

  3. Propagation-gated acceptance
       find_pending only returns proposals whose signal has
       ARRIVED at the acceptor's roots.  Speed of Brick 15
       directly gates the economy.

Ledger settles atomically (both reserves updated together) so
there's no inconsistent state.  The substrate takes a fee.

Dependency: brick14, brick15, brick16.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import PlantEndpoint, SignalRegisters
from brick15_signal_field import SignalField
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint,
    UNKNOWN_SENDER,
)


# ============================================================
# TradeLedger
# ============================================================

class TradeLedger:
    """Tracks proposals, executes settlements, collects fees.

    Endpoints register with the ledger at creation.  Proposals
    reference their proposer by ID; the ledger resolves the endpoint
    object for atomic settlement.
    """

    def __init__(self, fee_rate=0.05):
        self.proposals = {}
        self.next_id = 0
        self.fee_rate = float(fee_rate)
        self.completed_trades = []
        self.substrate_fee_pool = 0.0
        self.endpoints = {}

    def register_endpoint(self, ep):
        self.endpoints[ep.id] = ep

    def register_proposal(self, proposer_id, give_resource, want_resource,
                          amount, step, expires_in=50):
        pid = self.next_id
        self.next_id += 1
        self.proposals[pid] = {
            "id": pid,
            "proposer": proposer_id,
            "give_resource": give_resource,
            "want_resource": want_resource,
            "amount": float(amount),
            "step_created": step,
            "expires_at": step + expires_in,
        }
        return pid

    def find_pending(self, field, receiver_roots, step):
        """Pending proposals whose signal has ARRIVED at receiver's
        roots (per-field provenance)."""
        pending = []
        for pid, p in self.proposals.items():
            if step > p["expires_at"]:
                continue
            channel = f"trade:{p['give_resource']}:for:{p['want_resource']}"
            for r in receiver_roots:
                if field.get_from(r, channel, p["proposer"]) > 0.01:
                    pending.append(p)
                    break
        return pending

    def execute(self, pid, acceptor_ep, step):
        """Atomically settle the trade.  Returns (ok, reason)."""
        p = self.proposals.get(pid)
        if not p:
            return False, "unknown_proposal"
        if step > p["expires_at"]:
            del self.proposals[pid]
            return False, "expired"

        proposer_ep = self.endpoints.get(p["proposer"])
        if not proposer_ep:
            return False, "proposer_unknown"
        if proposer_ep is acceptor_ep:
            return False, "self_trade"

        give_r = p["give_resource"]
        want_r = p["want_resource"]
        amt = p["amount"]

        # reserve check (both sides)
        if getattr(proposer_ep, f"{give_r}_reserve", 0.0) < amt:
            return False, "proposer_insufficient"
        if getattr(acceptor_ep, f"{want_r}_reserve", 0.0) < amt:
            return False, "acceptor_insufficient"

        # transfer (both directions, then fee)
        setattr(proposer_ep, f"{give_r}_reserve",
                getattr(proposer_ep, f"{give_r}_reserve") - amt)
        setattr(acceptor_ep, f"{want_r}_reserve",
                getattr(acceptor_ep, f"{want_r}_reserve") - amt)
        setattr(acceptor_ep, f"{give_r}_reserve",
                getattr(acceptor_ep, f"{give_r}_reserve") + amt)
        setattr(proposer_ep, f"{want_r}_reserve",
                getattr(proposer_ep, f"{want_r}_reserve") + amt)

        fee = amt * self.fee_rate
        setattr(proposer_ep, f"{want_r}_reserve",
                max(0.0, getattr(proposer_ep, f"{want_r}_reserve") - fee))
        setattr(acceptor_ep, f"{give_r}_reserve",
                max(0.0, getattr(acceptor_ep, f"{give_r}_reserve") - fee))
        self.substrate_fee_pool += 2 * fee

        self.completed_trades.append({
            "id": pid, "step": step, "amount": amt,
            "proposer": p["proposer"], "acceptor": acceptor_ep.id,
            "give_resource": give_r, "want_resource": want_r,
            "fee_total": 2 * fee,
        })
        del self.proposals[pid]
        return True, "ok"


# ============================================================
# TradingEndpoint
# ============================================================

class TradingEndpoint(TrustAwareEndpoint):
    """TrustAwareEndpoint + trade methods.

    - emit() is overridden for trade: channels (cheaper — trades
      should be affordable)
    - propose_trade: emit signal + register proposal in ledger
    - evaluate_trades: observe signals (trust update) + filter by
      trust/resources + signal-arrival check
    - accept_trade: ledger.execute
    """

    def __init__(self, *args, trade_cost_per_unit=0.05, **kwargs):
        super().__init__(*args, **kwargs)
        self.trade_cost_per_unit = float(trade_cost_per_unit)
        self.trades_proposed = 0
        self.trades_accepted = 0

    def emit(self, field, channel, amount):
        if channel.startswith("trade:"):
            return self._emit_trade(field, channel, amount)
        return super().emit(field, channel, amount)

    def _emit_trade(self, field, channel, amount):
        if amount <= 0:
            return True
        cost = amount * self.trade_cost_per_unit
        if cost > self.carbon_reserve:
            return False
        self.carbon_reserve -= cost
        per_root = amount / len(self.roots)
        for r in self.roots:
            if hasattr(field, "add_from"):
                field.add_from(self.id, r, channel, per_root)
            else:
                field.add(r, channel, per_root)
        self.emitted_history.append((channel, amount, cost))
        return True

    def propose_trade(self, field, ledger, want_resource, amount, step,
                      expires_in=50):
        """Propose: offer `amount` of species.preferred_trade[0] for
        `amount` of want_resource."""
        give_resource = self.species.preferred_trade[0]
        channel = f"trade:{give_resource}:for:{want_resource}"
        if not self.emit(field, channel, amount):
            return None
        pid = ledger.register_proposal(
            self.id, give_resource, want_resource, amount, step, expires_in)
        self.trades_proposed += 1
        return pid

    def evaluate_trades(self, field, ledger, step, min_trust=0.5):
        """Observe trade signals (trust update) then find acceptable
        pending proposals."""
        observed = set()
        for r in self.roots:
            for ch in field.channels_at(r).keys():
                if ch.startswith("trade:"):
                    observed.add(ch)
        for ch in observed:
            if self.trust_model is not None:
                self.receive(field, ch)

        pending = ledger.find_pending(field, self.roots, step)
        acceptable = []
        for p in pending:
            if p["proposer"] == self.id:
                continue
            trust_channel = (f"trade:{p['give_resource']}:"
                             f"for:{p['want_resource']}")
            trust = (self.trust_model.trust(p["proposer"], trust_channel)
                     if self.trust_model is not None else 0.5)
            if trust < min_trust:
                continue
            if getattr(self, f"{p['want_resource']}_reserve", 0.0) < p["amount"]:
                continue
            acceptable.append(p)
        return acceptable

    def accept_trade(self, field, ledger, pid, step):
        ok, reason = ledger.execute(pid, self, step)
        if ok:
            self.trades_accepted += 1
        return ok, reason


# ============================================================
# Test helpers
# ============================================================

def _mini_substrate(n_agents):
    from brick1_hyphal_agent import HyphalAgent
    from brick2_viability_regulator import ViabilityRegulator
    from brick3_structural_memory import StructuralMemory
    from brick4_branching_controller import Mycelium

    mems = []
    for i in range(n_agents):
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
    my.tree = {i: (None if i == 0 else i - 1) for i in range(n_agents)}
    my.next_id = n_agents
    my.population_history = [n_agents]
    return my


def _setup_trade_scene(n_agents=3):
    """Two trading endpoints at different roots + provenance field
    + ledger + shared trust models."""
    sub = _mini_substrate(n_agents)
    field = ProvenanceSignalField(sub, diffusion_rate=0.4,
                                  default_decay=0.0)
    ledger = TradeLedger(fee_rate=0.05)
    A = TradingEndpoint("A", [0], "tomato",
                        carbon_reserve=10.0, nitrogen_reserve=1.0,
                        trust_model=TrustModel())
    B = TradingEndpoint("B", [n_agents - 1], "bean",
                        carbon_reserve=1.0, nitrogen_reserve=10.0,
                        trust_model=TrustModel())
    A.attach(sub)
    B.attach(sub)
    ledger.register_endpoint(A)
    ledger.register_endpoint(B)
    return sub, field, ledger, A, B


# ============================================================
# Validation Tests
# ============================================================

def test_ledger_registers_proposal():
    """Proposal registration works; IDs increment."""
    ledger = TradeLedger()
    pid1 = ledger.register_proposal("A", "carbon", "nitrogen", 5.0, step=0)
    pid2 = ledger.register_proposal("A", "carbon", "nitrogen", 3.0, step=1)
    assert pid1 == 0 and pid2 == 1
    assert ledger.proposals[pid1]["amount"] == 5.0
    print(f"  PASS proposal registration  pids={pid1},{pid2}")


def test_trade_requires_signal_arrival():
    """B at node 2 doesn't see A's proposal until signal propagates."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    # At step 1, signal hasn't reached B's root (node 2)
    acceptable = B.evaluate_trades(field, ledger, step=1, min_trust=0.0)
    assert len(acceptable) == 0, f"premature acceptance: {acceptable}"
    # After propagation, it arrives
    for _ in range(15):
        field.step(dt=1.0)
    acceptable = B.evaluate_trades(field, ledger, step=15, min_trust=0.0)
    assert len(acceptable) == 1, f"signal didn't arrive: {acceptable}"
    print(f"  PASS signal gates trade    step1=0  step15={len(acceptable)}")


def test_trade_requires_trust():
    """Without training, high min_trust blocks trade."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    # Very high trust threshold — B hasn't trained on A
    acceptable = B.evaluate_trades(field, ledger, step=15, min_trust=0.95)
    assert len(acceptable) == 0, f"trade allowed without trust: {acceptable}"
    print(f"  PASS trust gates trade    min_trust=0.95 → 0 acceptable")


def test_trust_builds_from_consistent_proposals():
    """A proposes consistently; B observes; trust grows; trade unlocks."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    # 5 rounds of consistent proposal + B observation
    for round_idx in range(5):
        A.propose_trade(field, ledger, "nitrogen", 5.0, step=round_idx)
        for _ in range(15):
            field.step(dt=1.0)
        B.evaluate_trades(field, ledger, step=round_idx * 15 + 15,
                          min_trust=0.0)   # observe, don't filter
        # clear proposal from ledger to force fresh proposal next round
        for pid in list(ledger.proposals.keys()):
            del ledger.proposals[pid]
        # reset signal so trust observation sees fresh signal
        field._provenance.clear()
    trust = B.trust_model.trust("A", "trade:carbon:for:nitrogen")
    assert trust > 0.85, f"trust didn't build: {trust}"
    print(f"  PASS trust builds          trust={trust:.3f}")


def test_trade_transfers_resources():
    """Successful trade: both sides updated, minus fee."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    A_carbon0, A_nitrogen0 = A.carbon_reserve, A.nitrogen_reserve
    B_carbon0, B_nitrogen0 = B.carbon_reserve, B.nitrogen_reserve
    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    ok, reason = B.accept_trade(field, ledger, pid, step=15)
    assert ok, f"trade failed: {reason}"
    # A gives 5 carbon (plus fee on received nitrogen = 5*0.05 = 0.25)
    assert abs(A.carbon_reserve - (A_carbon0 - 5.0)) < 1e-9
    assert abs(A.nitrogen_reserve - (A_nitrogen0 + 5.0 - 0.25)) < 1e-9
    # B gives 5 nitrogen (plus fee on received carbon = 0.25)
    assert abs(B.nitrogen_reserve - (B_nitrogen0 - 5.0)) < 1e-9
    assert abs(B.carbon_reserve - (B_carbon0 + 5.0 - 0.25)) < 1e-9
    print(f"  PASS resource transfer    A: C={A.carbon_reserve:.2f} N={A.nitrogen_reserve:.2f}  "
          f"B: C={B.carbon_reserve:.2f} N={B.nitrogen_reserve:.2f}")


def test_fee_collected():
    """Substrate fee pool grows by 2 × fee per trade."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    ok, _ = B.accept_trade(field, ledger, pid, step=15)
    assert ok
    # fee = 5.0 * 0.05 = 0.25; two sides → 0.5 into pool
    assert abs(ledger.substrate_fee_pool - 0.5) < 1e-9
    assert len(ledger.completed_trades) == 1
    print(f"  PASS fee collected        pool={ledger.substrate_fee_pool:.3f}")


def test_insufficient_resources_rejected():
    """B doesn't have enough want_resource → ledger rejects."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    B.nitrogen_reserve = 0.5   # too little
    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    ok, reason = B.accept_trade(field, ledger, pid, step=15)
    assert not ok and reason == "acceptor_insufficient", f"got {reason}"
    print(f"  PASS insufficient rejects  reason={reason}")


def test_self_trade_rejected():
    """Can't trade with self."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    ok, reason = A.accept_trade(field, ledger, pid, step=15)
    assert not ok and reason == "self_trade"
    print(f"  PASS self trade rejected   reason={reason}")


def test_expired_proposal_rejected():
    """Proposal past expires_at is rejected and cleaned."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0,
                          expires_in=5)
    for _ in range(15):
        field.step(dt=1.0)
    ok, reason = B.accept_trade(field, ledger, pid, step=20)
    assert not ok and reason == "expired", f"got {reason}"
    assert pid not in ledger.proposals
    print(f"  PASS expired rejected      reason={reason}")


def test_emission_costs_carbon():
    """Trade emission costs carbon (Brick 14's cost mechanism)."""
    sub, field, ledger, A, B = _setup_trade_scene(3)
    carbon_before = A.carbon_reserve
    A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    # cost = 5.0 * 0.05 = 0.25
    assert abs(A.carbon_reserve - (carbon_before - 0.25)) < 1e-9
    print(f"  PASS emission cost         {carbon_before:.2f} -> {A.carbon_reserve:.2f}")


def test_determinism():
    """Same setup + sequence → same outcome."""
    def run():
        np.random.seed(0)
        sub, field, ledger, A, B = _setup_trade_scene(3)
        pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
        for _ in range(15):
            field.step(dt=1.0)
        ok, reason = B.accept_trade(field, ledger, pid, step=15)
        return ok, A.carbon_reserve, B.nitrogen_reserve, ledger.substrate_fee_pool
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism           {r1}")


def test_interface_consistent():
    """Expected methods present."""
    ledger = TradeLedger()
    for m in ("register_endpoint", "register_proposal", "find_pending",
              "execute"):
        assert hasattr(ledger, m) and callable(getattr(ledger, m))
    A = TradingEndpoint("A", [0], "tomato")
    for m in ("propose_trade", "evaluate_trades", "accept_trade"):
        assert hasattr(A, m) and callable(getattr(A, m))
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 17 — Resource Exchange Validation")
    print("=" * 72)
    test_ledger_registers_proposal()
    test_trade_requires_signal_arrival()
    test_trade_requires_trust()
    test_trust_builds_from_consistent_proposals()
    test_trade_transfers_resources()
    test_fee_collected()
    test_insufficient_resources_rejected()
    test_self_trade_rejected()
    test_expired_proposal_rejected()
    test_emission_costs_carbon()
    test_determinism()
    test_interface_consistent()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Watch two endpoints trade: A (tomato) wants nitrogen, B (bean)
    wants carbon.  A proposes; signal propagates; B accepts; both
    reserves shift; substrate takes a fee."""
    sub, field, ledger, A, B = _setup_trade_scene(4)
    A_reserve_c_before = A.carbon_reserve
    A_reserve_n_before = A.nitrogen_reserve
    B_reserve_c_before = B.carbon_reserve
    B_reserve_n_before = B.nitrogen_reserve

    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    history_conc = [field.get_from(3, "trade:carbon:for:nitrogen", "A")]
    accepted_step = None
    for t in range(1, 25):
        field.step(dt=1.0)
        history_conc.append(field.get_from(3, "trade:carbon:for:nitrogen", "A"))
        acceptable = B.evaluate_trades(field, ledger, step=t, min_trust=0.0)
        if acceptable and accepted_step is None:
            ok, reason = B.accept_trade(field, ledger, pid, step=t)
            if ok:
                accepted_step = t
                break

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    # panel 1: signal arrival at B
    ax = axes[0]
    ax.plot(history_conc, lw=2, color="darkorange")
    if accepted_step is not None:
        ax.axvline(accepted_step, color="red", ls="--",
                   label=f"trade executed at step {accepted_step}")
    ax.set_xlabel("step")
    ax.set_ylabel("signal concentration at B's root")
    ax.set_title("Signal arrival gates acceptance")
    ax.legend(); ax.grid(alpha=0.3)

    # panel 2: reserves before/after
    ax2 = axes[1]
    labels = ["A carbon", "A nitrogen", "B carbon", "B nitrogen"]
    before = [A_reserve_c_before, A_reserve_n_before,
              B_reserve_c_before, B_reserve_n_before]
    after = [A.carbon_reserve, A.nitrogen_reserve,
             B.carbon_reserve, B.nitrogen_reserve]
    x = np.arange(4)
    w = 0.35
    ax2.bar(x - w / 2, before, w, label="before", color="steelblue")
    ax2.bar(x + w / 2, after, w, label="after", color="seagreen")
    ax2.set_xticks(x); ax2.set_xticklabels(labels)
    ax2.legend()
    ax2.set_title(f"Reserves  (fee pool: {ledger.substrate_fee_pool:.2f})")
    ax2.grid(alpha=0.3, axis="y")

    plt.suptitle("Brick 17 — Resource Exchange", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
