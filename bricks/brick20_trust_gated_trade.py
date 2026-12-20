"""
brick20_trust_gated_trade.py
============================
Brick 20 of the artificial mycelial network architecture.

Makes trade prices trust-dependent.

  - PricingLedger(TradeLedger):
      effective_rate(trust) = 1.0 + (1 - trust) * rate_penalty
      Below min_trust -> trade rejected ("untrusted")
      quote(pid, trust) -> (rate, effective_want)
      execute_with_rate(pid, acceptor, step, rate) — asymmetric settlement

  - TrustTradingEndpoint(TradingEndpoint):
      accept_trade reads receiver's trust in proposer, quotes rate,
      executes with trust-adjusted amounts.

  - Fallback: TrustTradingEndpoint + plain TradeLedger -> Brick 17
    behavior (fair rate).  TradingEndpoint + PricingLedger -> Brick 17
    behavior (no pricing on Brick 17 acceptor).

Dependency: brick14, brick16, brick17, brick18 (for _mini_substrate).
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import Species
from brick16_trust_and_cost import (
    ProvenanceSignalField, TrustModel, TrustAwareEndpoint,
)
from brick17_resource_exchange import TradeLedger, TradingEndpoint
from brick18_collective_response import _mini_substrate


# ============================================================
# Brick 20a: PricingLedger
# ============================================================

class PricingLedger(TradeLedger):
    """TradeLedger with trust-dependent pricing.

    Trust ranges over [0, 1].  Rate = 1.0 + (1 - trust) * rate_penalty.
      trust = 1.0  -> rate = 1.0 (fair)
      trust = 0.5  -> rate = 1.5 (50% premium, penalty=1.0)
      trust = 0.0  -> rate = 2.0 (100% premium, penalty=1.0)

    Below min_trust: no trade allowed (returns None from quote).
    rate_penalty = 0.0: pricing disabled (fair rate always).

    Settlement asymmetry: proposer gives `amount` of give_resource,
    receives `amount / rate` of want_resource.  Receiver's fee is
    on the give_amount; proposer's fee is on the want_amount.
    """

    def __init__(self, fee_rate=0.05, rate_penalty=1.0, min_trust=0.3):
        super().__init__(fee_rate)
        self.rate_penalty = float(rate_penalty)
        self.min_trust = float(min_trust)
        self.rate_history = {}   # proposer_id -> list of rates applied

    def effective_rate(self, trust):
        """Return rate or None if trust is below min_trust."""
        if trust < self.min_trust:
            return None
        return 1.0 + (1.0 - trust) * self.rate_penalty

    def quote(self, pid, trust):
        """Return (rate, effective_want_amount) or (None, None)."""
        p = self.proposals.get(pid)
        if not p:
            return None, None
        rate = self.effective_rate(trust)
        if rate is None:
            return None, None
        return rate, p["amount"] / rate

    def execute_with_rate(self, pid, acceptor_ep, step, rate):
        """Settle trade with asymmetric rate: proposer gives full
        amount, receives amount/rate.  Fee on both received amounts."""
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
        give_amt = float(p["amount"])
        want_amt = give_amt / rate

        if getattr(proposer_ep, f"{give_r}_reserve", 0.0) < give_amt:
            return False, "proposer_insufficient"
        if getattr(acceptor_ep, f"{want_r}_reserve", 0.0) < want_amt:
            return False, "acceptor_insufficient"

        setattr(proposer_ep, f"{give_r}_reserve",
                getattr(proposer_ep, f"{give_r}_reserve") - give_amt)
        setattr(acceptor_ep, f"{want_r}_reserve",
                getattr(acceptor_ep, f"{want_r}_reserve") - want_amt)
        setattr(acceptor_ep, f"{give_r}_reserve",
                getattr(acceptor_ep, f"{give_r}_reserve") + give_amt)
        setattr(proposer_ep, f"{want_r}_reserve",
                getattr(proposer_ep, f"{want_r}_reserve") + want_amt)

        fee_p = want_amt * self.fee_rate
        fee_a = give_amt * self.fee_rate
        setattr(proposer_ep, f"{want_r}_reserve",
                max(0.0, getattr(proposer_ep, f"{want_r}_reserve") - fee_p))
        setattr(acceptor_ep, f"{give_r}_reserve",
                max(0.0, getattr(acceptor_ep, f"{give_r}_reserve") - fee_a))
        self.substrate_fee_pool += fee_p + fee_a

        self.completed_trades.append({
            "id": pid, "step": step,
            "give_amount": give_amt, "want_amount": want_amt,
            "rate": rate,
            "proposer": p["proposer"], "acceptor": acceptor_ep.id,
            "give_resource": give_r, "want_resource": want_r,
            "fee_total": fee_p + fee_a,
        })
        self.rate_history.setdefault(p["proposer"], []).append(rate)
        del self.proposals[pid]
        return True, "ok"


# ============================================================
# Brick 20b: TrustTradingEndpoint
# ============================================================

class TrustTradingEndpoint(TradingEndpoint):
    """TradingEndpoint with trust-gated pricing.

    If ledger is a PricingLedger, accept_trade computes the rate
    from the receiver's trust in the proposer and executes with
    the rate-adjusted amount.  Otherwise falls back to Brick 17.
    """

    def accept_trade(self, field, ledger, pid, step):
        if isinstance(ledger, PricingLedger):
            p = ledger.proposals.get(pid)
            if not p:
                return False, "unknown_proposal"
            channel = f"trade:{p['give_resource']}:for:{p['want_resource']}"
            trust = (self.trust_model.trust(p["proposer"], channel)
                     if self.trust_model is not None else 1.0)
            rate, _ = ledger.quote(pid, trust)
            if rate is None:
                return False, "untrusted"
            ok, reason = ledger.execute_with_rate(pid, self, step, rate)
            if ok:
                self.trades_accepted += 1
            return ok, reason
        return super().accept_trade(field, ledger, pid, step)


# ============================================================
# Test helpers
# ============================================================

def _setup_priced(trust_value, n_agents=3, rate_penalty=1.0,
                  min_trust=0.3):
    """Setup with a specific trust value pre-loaded on B."""
    sub = _mini_substrate(n_agents)
    field = ProvenanceSignalField(sub, diffusion_rate=0.4,
                                  default_decay=0.0)
    ledger = PricingLedger(fee_rate=0.05, rate_penalty=rate_penalty,
                           min_trust=min_trust)
    A = TrustTradingEndpoint(
        "A", [0], "tomato",
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel())
    B = TrustTradingEndpoint(
        "B", [n_agents - 1], "bean",
        carbon_reserve=0.0, nitrogen_reserve=10.0,
        trust_model=TrustModel())
    B.trust_model.trust_scores[("A", "trade:carbon:for:nitrogen")] = trust_value
    A.attach(sub)
    B.attach(sub)
    ledger.register_endpoint(A)
    ledger.register_endpoint(B)
    return sub, field, ledger, A, B


def _run_one_trade(trust_value, rate_penalty=1.0, min_trust=0.3,
                   amount=5.0):
    sub, field, ledger, A, B = _setup_priced(
        trust_value, rate_penalty=rate_penalty, min_trust=min_trust)
    pid = A.propose_trade(field, ledger, "nitrogen", amount, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    ok, reason = B.accept_trade(field, ledger, pid, step=15)
    return ok, reason, ledger, A, B, pid


# ============================================================
# Validation Tests
# ============================================================

def test_pricing_rate_calculation():
    """effective_rate follows 1.0 + (1-trust)*penalty for a range of
    trust values."""
    ledger = PricingLedger(rate_penalty=1.0, min_trust=0.3)
    assert abs(ledger.effective_rate(1.0) - 1.0) < 1e-9
    assert abs(ledger.effective_rate(0.5) - 1.5) < 1e-9
    assert abs(ledger.effective_rate(0.3) - 1.7) < 1e-9
    print("  PASS pricing rate calc   trust 1.0->1.0, 0.5->1.5, 0.3->1.7")


def test_high_trust_better_rate():
    """trust=0.9 -> rate=1.1."""
    ledger = PricingLedger(rate_penalty=1.0, min_trust=0.3)
    rate = ledger.effective_rate(0.9)
    assert abs(rate - 1.1) < 1e-9, f"got {rate}"
    print(f"  PASS high trust rate     0.9 -> {rate:.2f}")


def test_low_trust_punitive_rate():
    """trust=0.4 -> rate=1.6."""
    ledger = PricingLedger(rate_penalty=1.0, min_trust=0.3)
    rate = ledger.effective_rate(0.4)
    assert abs(rate - 1.6) < 1e-9, f"got {rate}"
    print(f"  PASS low trust rate      0.4 -> {rate:.2f}")


def test_untrusted_rejected():
    """trust below min_trust -> effective_rate None, trade rejected."""
    ledger = PricingLedger(rate_penalty=1.0, min_trust=0.3)
    assert ledger.effective_rate(0.29) is None
    assert ledger.effective_rate(0.0) is None

    ok, reason, *_ = _run_one_trade(trust_value=0.2)
    assert not ok and reason == "untrusted", f"got {reason}"
    print(f"  PASS untrusted rejected   reason={reason}")


def test_rate_penalty_zero_no_discount():
    """penalty=0.0 -> rate=1.0 for all trust >= min."""
    ledger = PricingLedger(rate_penalty=0.0, min_trust=0.3)
    assert abs(ledger.effective_rate(1.0) - 1.0) < 1e-9
    assert abs(ledger.effective_rate(0.4) - 1.0) < 1e-9
    assert ledger.effective_rate(0.2) is None
    print("  PASS penalty=0 no discount  trust 0.4 -> 1.0, 0.2 -> None")


def test_quote_returns_effective_want():
    """quote(pid, trust) returns (rate, amount/rate)."""
    ledger = PricingLedger(rate_penalty=1.0, min_trust=0.3)
    ledger.register_proposal("A", "carbon", "nitrogen", 5.0, step=0)
    rate, want = ledger.quote(0, 0.5)
    assert abs(rate - 1.5) < 1e-9
    assert abs(want - 5.0 / 1.5) < 1e-9
    print(f"  PASS quote returns        rate={rate:.2f}, want={want:.2f}")


def test_trade_executes_with_pricing():
    """Full trade at trust=0.5 (rate 1.5): A gives 5C, receives 3.17N."""
    ok, reason, ledger, A, B, _ = _run_one_trade(trust_value=0.5)
    assert ok, f"trade failed: {reason}"
    # A gives 5 carbon -> 5.0 left (started at 10)
    assert abs(A.carbon_reserve - 5.0) < 1e-9, f"A carbon={A.carbon_reserve}"
    # A gets 5/1.5 = 3.333 N minus 5% fee = 3.1667
    assert abs(A.nitrogen_reserve - 3.1667) < 1e-2, \
        f"A nitrogen={A.nitrogen_reserve}"
    # B gives 3.333 N -> 6.667 left
    assert abs(B.nitrogen_reserve - 6.6667) < 1e-2, \
        f"B nitrogen={B.nitrogen_reserve}"
    # B gets 5 C minus 5% fee = 4.75
    assert abs(B.carbon_reserve - 4.75) < 1e-9, f"B carbon={B.carbon_reserve}"
    print(f"  PASS trade at rate 1.5   A N={A.nitrogen_reserve:.2f}, "
          f"B C={B.carbon_reserve:.2f}")


def test_fee_computed_asymmetrically():
    """Fee on each received amount — differs because amounts differ."""
    ok, _, ledger, A, B, _ = _run_one_trade(trust_value=0.5)
    assert ok
    # fee_p = 3.333 * 0.05 = 0.1667 (A's fee on received N)
    # fee_a = 5.0 * 0.05 = 0.25 (B's fee on received C)
    # pool = 0.4167
    expected = 5.0 / 1.5 * 0.05 + 5.0 * 0.05
    assert abs(ledger.substrate_fee_pool - expected) < 1e-6, \
        f"fee pool {ledger.substrate_fee_pool} != {expected}"
    print(f"  PASS asymmetric fees      pool={ledger.substrate_fee_pool:.3f}")


def test_rate_history_tracked():
    """rate_history[proposer] logs each rate applied."""
    ok, _, ledger, A, B, _ = _run_one_trade(trust_value=0.5)
    assert ok
    assert "A" in ledger.rate_history
    assert abs(ledger.rate_history["A"][0] - 1.5) < 1e-9
    print(f"  PASS rate history         A rates={ledger.rate_history['A']}")


def test_fallback_to_brick17_ledger():
    """TrustTradingEndpoint with plain TradeLedger -> Brick 17 behavior."""
    sub = _mini_substrate(3)
    field = ProvenanceSignalField(sub, diffusion_rate=0.4, default_decay=0.0)
    ledger = TradeLedger(fee_rate=0.05)   # plain ledger
    A = TrustTradingEndpoint(
        "A", [0], "tomato",
        carbon_reserve=10.0, nitrogen_reserve=0.0,
        trust_model=TrustModel())
    B = TrustTradingEndpoint(
        "B", [2], "bean",
        carbon_reserve=0.0, nitrogen_reserve=10.0,
        trust_model=TrustModel())
    B.trust_model.trust_scores[("A", "trade:carbon:for:nitrogen")] = 0.5
    A.attach(sub)
    B.attach(sub)
    ledger.register_endpoint(A)
    ledger.register_endpoint(B)
    pid = A.propose_trade(field, ledger, "nitrogen", 5.0, step=0)
    for _ in range(15):
        field.step(dt=1.0)
    ok, reason = B.accept_trade(field, ledger, pid, step=15)
    assert ok, f"fallback trade failed: {reason}"
    # Fair rate: A gives 5 C, gets 5 N minus fee 0.25
    assert abs(A.nitrogen_reserve - 4.75) < 1e-9, \
        f"fallback should be fair: A nitrogen={A.nitrogen_reserve}"
    print(f"  PASS fallback fair rate   A N={A.nitrogen_reserve:.2f} "
          f"(expected 4.75)")


def test_effective_want_increases_with_trust():
    """Higher trust -> more want received."""
    # trust 0.3 (rate 1.7): want = 5/1.7 = 2.94
    # trust 0.9 (rate 1.1): want = 5/1.1 = 4.55
    _, _, ledger_low, A_low, _, _ = _run_one_trade(trust_value=0.3)
    _, _, ledger_high, A_high, _, _ = _run_one_trade(trust_value=0.9)
    assert A_high.nitrogen_reserve > A_low.nitrogen_reserve + 1.0, \
        f"high trust gave {A_high.nitrogen_reserve:.2f}, " \
        f"low gave {A_low.nitrogen_reserve:.2f}"
    print(f"  PASS want grows with trust  low={A_low.nitrogen_reserve:.2f}, "
          f"high={A_high.nitrogen_reserve:.2f}")


def test_determinism():
    """Same setup + sequence -> identical outcome."""
    def run():
        ok, reason, ledger, A, B, _ = _run_one_trade(trust_value=0.5)
        return (ok, reason, round(A.nitrogen_reserve, 6),
                round(B.carbon_reserve, 6), round(ledger.substrate_fee_pool, 6))
    r1 = run()
    r2 = run()
    assert r1 == r2, f"nondeterministic: {r1} vs {r2}"
    print(f"  PASS determinism          {r1}")


def test_interface_consistent():
    """Expected methods present."""
    ledger = PricingLedger()
    for m in ("effective_rate", "quote", "execute_with_rate",
              "register_endpoint", "register_proposal", "execute"):
        assert hasattr(ledger, m) and callable(getattr(ledger, m))
    ep = TrustTradingEndpoint("E", [0], "tomato")
    for m in ("accept_trade", "propose_trade", "evaluate_trades"):
        assert hasattr(ep, m) and callable(getattr(ep, m))
    print("  PASS interface consistent")


def run_all_tests():
    print("=" * 72)
    print(" Brick 20 — Trust-Gated Trade Validation")
    print("=" * 72)
    test_pricing_rate_calculation()
    test_high_trust_better_rate()
    test_low_trust_punitive_rate()
    test_untrusted_rejected()
    test_rate_penalty_zero_no_discount()
    test_quote_returns_effective_want()
    test_trade_executes_with_pricing()
    test_fee_computed_asymmetrically()
    test_rate_history_tracked()
    test_fallback_to_brick17_ledger()
    test_effective_want_increases_with_trust()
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
       Left:  rate vs trust for various rate_penalty values
       Right: effective want received for a 5.0-carbon trade at
              different trust levels (rate_penalty=1.0)
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # Panel 1: rate curves
    ax = axes[0]
    trusts = np.linspace(0.3, 1.0, 100)
    for penalty, color in [(0.0, "gray"), (0.5, "steelblue"),
                            (1.0, "darkorange"), (1.5, "firebrick")]:
        rates = 1.0 + (1.0 - trusts) * penalty
        ax.plot(trusts, rates, lw=2, color=color,
                label=f"penalty={penalty}")
    ax.axhline(1.0, color="black", ls=":", alpha=0.5, label="fair rate (1.0)")
    ax.axvline(0.3, color="red", ls="--", alpha=0.4,
               label="min_trust (0.3)")
    ax.set_xlabel("trust")
    ax.set_ylabel("effective rate (proposer overpays by this factor)")
    ax.set_title("Rate vs trust\n(proposer's cost for the same want amount)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    # Panel 2: effective want received
    ax2 = axes[1]
    trust_levels = [0.3, 0.5, 0.7, 0.9, 1.0]
    amount = 5.0
    rate_penalty = 1.0
    wants = []
    for t in trust_levels:
        rate = 1.0 + (1.0 - t) * rate_penalty
        wants.append(amount / rate)
    bars = ax2.bar([str(t) for t in trust_levels], wants,
                   color="seagreen", edgecolor="k", alpha=0.85)
    ax2.set_xlabel("acceptor's trust in proposer")
    ax2.set_ylabel("effective nitrogen received")
    ax2.set_title(f"Proposer offers 5.0 carbon, gets N at each trust level\n"
                  f"(rate_penalty=1.0)")
    for bar, w in zip(bars, wants):
        ax2.text(bar.get_x() + bar.get_width() / 2,
                 w + 0.05, f"{w:.2f}", ha="center", fontsize=9)
    ax2.grid(alpha=0.3, axis="y")
    ax2.set_ylim(0, 5.5)

    plt.suptitle("Brick 20 — Trust-Gated Trade  "
                 "(low trust = worse rate for proposer)", fontsize=13)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
