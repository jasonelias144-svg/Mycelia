"""
brick16_trust_and_cost.py
=========================
Brick 16 of the artificial mycelial network architecture.

Adds trust to the endpoint layer:

  1. ProvenanceSignalField(SignalField)
     - Tracks per-sender concentration at each node.
     - Propagates provenance proportionally to source composition.
     - delivered_from(node, channel) -> {sender -> conc}

  2. TrustModel
     - Per (sender, channel): Welford online stats + trust score
     - trust = Bayesian blend (prior_weight * initial + n * consistency)
     - consistency = 1 / (1 + cv²)   (1.0 = perfectly consistent)
     - trust decays toward initial without observation
     - unknown senders -> initial_trust

  3. TrustAwareEndpoint(PlantEndpoint)
     - Emits with provenance (field.add_from with self.id)
     - Senses trust-weighted effective signal
     - receive() observes senders, then senses and responds

The substrate is still READ-ONLY (Bricks 1-13 unchanged).
Brick 14 (PlantEndpoint), Brick 15 (SignalField) unchanged.
Mixed usage works via optional parameters — Brick 16 is additive.

Dependency: brick1..brick7, brick14, brick15.
"""

import numpy as np
import matplotlib.pyplot as plt
from brick14_endpoint_agent import PlantEndpoint, SignalRegisters, SPECIES_LIBRARY
from brick15_signal_field import SignalField

UNKNOWN_SENDER = "UNKNOWN"


# ============================================================
# Brick 16a: ProvenanceSignalField
# ============================================================

class ProvenanceSignalField(SignalField):
    """SignalField with per-sender provenance tracking."""

    def __init__(self, substrate, **kwargs):
        super().__init__(substrate, **kwargs)
        self._provenance = {}   # agent_id -> {channel: {sender_id: conc}}

    def clear(self):
        self._provenance.clear()

    # --- read API (drop-in for SignalField) ---
    def get(self, agent_id, channel):
        d = self._provenance.get(agent_id, {}).get(channel, {})
        return float(sum(d.values()))

    def get_from(self, agent_id, channel, sender_id):
        return float(self._provenance.get(agent_id, {}).get(channel, {})
                     .get(sender_id, 0.0))

    def delivered_from(self, agent_id, channel):
        return dict(self._provenance.get(agent_id, {}).get(channel, {}))

    def channels_at(self, agent_id):
        result = {}
        for ch, sender_dict in self._provenance.get(agent_id, {}).items():
            result[ch] = float(sum(sender_dict.values()))
        return result

    def total_concentration(self):
        total = 0.0
        for agent_dict in self._provenance.values():
            for sender_dict in agent_dict.values():
                total += sum(sender_dict.values())
        return float(total)

    # --- write API ---
    def add(self, agent_id, channel, delta):
        self.add_from(UNKNOWN_SENDER, agent_id, channel, delta)

    def add_from(self, sender_id, agent_id, channel, delta):
        if delta == 0:
            return
        agent_dict = self._provenance.setdefault(agent_id, {})
        sender_dict = agent_dict.setdefault(channel, {})
        new_val = sender_dict.get(sender_id, 0.0) + delta
        if new_val <= 1e-12:
            sender_dict.pop(sender_id, None)
            if not sender_dict:
                agent_dict.pop(channel, None)
                if not agent_dict:
                    self._provenance.pop(agent_id, None)
        else:
            sender_dict[sender_id] = float(new_val)

    def set(self, agent_id, channel, value):
        if agent_id in self._provenance:
            self._provenance[agent_id].pop(channel, None)
            if not self._provenance[agent_id]:
                self._provenance.pop(agent_id, None)
        if value > 0:
            self.add_from(UNKNOWN_SENDER, agent_id, channel, value)

    # --- dynamics ---
    def _propagate(self, dt):
        live = self._live_ids()
        edges = [(p, c) for (p, c) in self._edges()
                 if p in live and c in live]
        if not edges:
            return
        channels = set()
        for agent_dict in self._provenance.values():
            channels.update(agent_dict.keys())
        if not channels:
            return

        for channel in channels:
            conc = {aid: self.get(aid, channel) for aid in live}

            bulk_deltas = []
            outflow = {}
            for p, c in edges:
                w = self._edge_weight(p, c)
                r = min(self.diffusion_rate * w, self.max_effective_rate)
                if r <= 0.0:
                    continue
                delta = r * (conc.get(p, 0.0) - conc.get(c, 0.0)) * dt
                if delta == 0.0:
                    continue
                if delta > 0:
                    outflow[p] = outflow.get(p, 0.0) + delta
                else:
                    outflow[c] = outflow.get(c, 0.0) + (-delta)
                bulk_deltas.append((p, c, delta))

            scale = {}
            for aid, out in outflow.items():
                avail = conc.get(aid, 0.0)
                if out > avail and out > 0:
                    scale[aid] = avail / out

            attributed = []
            for p, c, delta in bulk_deltas:
                if delta > 0:
                    s = scale.get(p, 1.0)
                    d = delta * s
                    source, target = p, c
                else:
                    s = scale.get(c, 1.0)
                    d = -delta * s
                    source, target = c, p
                source_prov = self.delivered_from(source, channel)
                source_total = sum(source_prov.values())
                if source_total <= 0:
                    continue
                for sender, sender_conc in source_prov.items():
                    fraction = sender_conc / source_total
                    attributed.append((sender, source, -d * fraction))
                    attributed.append((sender, target, +d * fraction))

            for sender, agent, delta in attributed:
                self.add_from(sender, agent, channel, delta)

    def _decay(self, dt):
        for aid in list(self._provenance.keys()):
            agent_dict = self._provenance[aid]
            for ch in list(agent_dict.keys()):
                sender_dict = agent_dict[ch]
                rate = self.decay_rates.get(ch, self.default_decay)
                factor = 1.0 - rate * dt
                for sender in list(sender_dict.keys()):
                    sender_dict[sender] *= factor
                    if sender_dict[sender] < 1e-9:
                        del sender_dict[sender]
                if not sender_dict:
                    agent_dict.pop(ch, None)
            if not agent_dict:
                self._provenance.pop(aid, None)


# ============================================================
# Brick 16b: TrustModel
# ============================================================

class TrustModel:
    """Receiver-side trust tracker.

    Per (sender, channel), tracks Welford stats over observed magnitudes
    and computes a trust score.  High consistency (low cv²) -> high trust.
    Trust decays toward initial_trust without observation.
    """

    def __init__(self, initial_trust=0.5, prior_weight=2.0,
                 decay_rate=0.01, min_observations=3):
        self.initial_trust = float(initial_trust)
        self.prior_weight = float(prior_weight)
        self.decay_rate = float(decay_rate)
        self.min_observations = int(min_observations)
        self.trust_scores = {}   # (sender, channel) -> float
        self.stats = {}          # (sender, channel) -> {n, mean, m2}

    def observe(self, sender_id, channel, magnitude):
        key = (sender_id, channel)
        st = self.stats.setdefault(key, {"n": 0, "mean": 0.0, "m2": 0.0})
        st["n"] += 1
        delta = magnitude - st["mean"]
        st["mean"] += delta / st["n"]
        st["m2"] += delta * (magnitude - st["mean"])
        if st["n"] >= self.min_observations:
            variance = st["m2"] / st["n"]
            if st["mean"] < 1e-9:
                consistency = 0.0
            else:
                cv2 = variance / (st["mean"] ** 2)
                consistency = 1.0 / (1.0 + cv2)
            self.trust_scores[key] = (
                self.prior_weight * self.initial_trust
                + st["n"] * consistency
            ) / (self.prior_weight + st["n"])

    def trust(self, sender_id, channel):
        return self.trust_scores.get((sender_id, channel),
                                     self.initial_trust)

    def step(self, dt=1.0):
        for key in list(self.trust_scores.keys()):
            current = self.trust_scores[key]
            self.trust_scores[key] = (
                current + (self.initial_trust - current)
                * self.decay_rate * dt
            )


# ============================================================
# Brick 16c: TrustAwareEndpoint
# ============================================================

class TrustAwareEndpoint(PlantEndpoint):
    """PlantEndpoint with optional trust-weighted interpretation.

    If trust_model is None (or field lacks provenance), behaves
    identically to PlantEndpoint.  Otherwise:
      - emit uses field.add_from(self.id, ...) so provenance is tracked
      - sense computes trust-weighted effective signal
      - receive observes senders, then senses and responds
    """

    def __init__(self, *args, trust_model=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.trust_model = trust_model

    def emit(self, field, channel, amount):
        if not hasattr(field, "add_from"):
            return super().emit(field, channel, amount)
        if amount <= 0:
            return True
        cost_per_unit = self.species.emission_cost.get(channel, 0.5)
        total_cost = amount * cost_per_unit
        if total_cost > self.carbon_reserve:
            return False
        self.carbon_reserve -= total_cost
        per_root = amount / len(self.roots)
        for r in self.roots:
            field.add_from(self.id, r, channel, per_root)
        self.emitted_history.append((channel, amount, total_cost))
        return True

    def sense(self, field, channel):
        if self.trust_model is None or not hasattr(field, "delivered_from"):
            return super().sense(field, channel)
        total = 0.0
        for r in self.roots:
            delivered = field.delivered_from(r, channel)
            for sender, conc in delivered.items():
                t = self.trust_model.trust(sender, channel)
                total += conc * t
        avg = total / len(self.roots)
        sensitivity = self.species.defense_sensitivity.get(channel, 1.0)
        return avg * sensitivity

    def receive(self, field, channel):
        if self.trust_model is None or not hasattr(field, "delivered_from"):
            return super().receive(field, channel)
        aggregated = {}
        for r in self.roots:
            for sender, conc in field.delivered_from(r, channel).items():
                if sender == UNKNOWN_SENDER:
                    continue
                aggregated[sender] = aggregated.get(sender, 0.0) + conc
        n = len(self.roots)
        for sender, total in aggregated.items():
            self.trust_model.observe(sender, channel, total / n)
        sensed = self.sense(field, channel)
        if sensed >= self.species.defense_threshold:
            self.defense_readiness = min(
                1.0, self.defense_readiness + sensed * 0.5)
            self.received_history.append((channel, sensed))
        return sensed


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


# ============================================================
# Validation Tests
# ============================================================

def test_provenance_tracks_sender():
    """Emit from H -> delivered_from shows H."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    h = TrustAwareEndpoint("H", [0], "tomato")
    h.attach(my)
    h.emit(field, "herbivory", 0.5)
    assert abs(field.get_from(0, "herbivory", "H") - 0.5) < 1e-9
    assert "H" in field.delivered_from(0, "herbivory")
    print(f"  PASS provenance tracked   H conc = {field.get_from(0, 'herbivory', 'H'):.3f}")


def test_provenance_unknown_bucket():
    """Plain add() -> UNKNOWN sender bucket."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    field.add(0, "herbivory", 0.7)
    delivered = field.delivered_from(0, "herbivory")
    assert UNKNOWN_SENDER in delivered
    assert abs(delivered[UNKNOWN_SENDER] - 0.7) < 1e-9
    print(f"  PASS unknown bucket       UNKNOWN = {delivered[UNKNOWN_SENDER]:.3f}")


def test_provenance_two_senders():
    """Two senders tracked separately at same node."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    h = TrustAwareEndpoint("H", [0], "tomato")
    l = TrustAwareEndpoint("L", [0], "tomato")
    h.attach(my); l.attach(my)
    h.emit(field, "herbivory", 0.5)
    l.emit(field, "herbivory", 0.3)
    delivered = field.delivered_from(0, "herbivory")
    assert abs(delivered["H"] - 0.5) < 1e-9
    assert abs(delivered["L"] - 0.3) < 1e-9
    assert abs(field.get(0, "herbivory") - 0.8) < 1e-9
    print(f"  PASS two senders tracked  H={delivered['H']:.2f} L={delivered['L']:.2f} total={field.get(0, 'herbivory'):.2f}")


def test_provenance_propagates_and_attributes():
    """Signal from H at node 2 propagates to node 0, still attributed to H."""
    my = _mini_substrate(3)
    field = ProvenanceSignalField(my, diffusion_rate=0.4, default_decay=0.0)
    h = TrustAwareEndpoint("H", [2], "tomato")
    h.attach(my)
    h.emit(field, "herbivory", 1.0)
    for _ in range(15):
        field.step(dt=1.0)
    d0 = field.delivered_from(0, "herbivory")
    assert "H" in d0 and d0["H"] > 0.1, f"signal not propagated: {d0}"
    print(f"  PASS attribute propagates H at node 0 = {d0['H']:.3f}")


def test_provenance_conserves():
    """Total concentration conserved through propagation (no decay)."""
    my = _mini_substrate(4)
    field = ProvenanceSignalField(my, diffusion_rate=0.3, default_decay=0.0)
    h = TrustAwareEndpoint("H", [0], "tomato")
    h.attach(my)
    h.emit(field, "herbivory", 1.0)
    for _ in range(20):
        field.step(dt=1.0)
    total = field.total_concentration()
    assert abs(total - 1.0) < 1e-6, f"total={total}"
    print(f"  PASS provenance conserved total={total:.6f}")


def test_trust_initial():
    """Unknown sender -> initial_trust."""
    tm = TrustModel(initial_trust=0.5)
    assert tm.trust("nobody", "herbivory") == 0.5
    print(f"  PASS trust initial        0.500")


def test_trust_grows_consistent():
    """10 consistent observations -> trust > 0.8."""
    tm = TrustModel()
    for _ in range(10):
        tm.observe("H", "herbivory", 0.5)
    t = tm.trust("H", "herbivory")
    assert t > 0.8, f"trust too low: {t}"
    print(f"  PASS trust grows          {t:.3f}")


def test_trust_drops_inconsistent():
    """10 alternating observations -> trust < 0.7."""
    tm = TrustModel()
    for i in range(10):
        tm.observe("L", "herbivory", 0.01 if i % 2 == 0 else 0.99)
    t = tm.trust("L", "herbivory")
    assert t < 0.7, f"trust too high: {t}"
    print(f"  PASS trust drops          {t:.3f}")


def test_trust_decays():
    """Trust decays toward initial without observation."""
    tm = TrustModel(initial_trust=0.5, decay_rate=0.1)
    tm.trust_scores[("H", "herbivory")] = 0.9
    for _ in range(50):
        tm.step(dt=1.0)
    t = tm.trust("H", "herbivory")
    assert t < 0.9, f"no decay: {t}"
    assert t > 0.5, f"overshot to {t}"
    print(f"  PASS trust decays         0.900 -> {t:.3f}")


def test_honest_vs_liar_defense():
    """Honest sender triggers defense; liar's identical-magnitude signal doesn't."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    receiver = TrustAwareEndpoint("R", [0], "tomato", trust_model=TrustModel())
    honest = TrustAwareEndpoint("H", [0], "tomato")
    liar = TrustAwareEndpoint("L", [0], "tomato")
    receiver.attach(my); honest.attach(my); liar.attach(my)

    for i in range(10):
        honest.emit(field, "herbivory", 0.5)
        liar.emit(field, "herbivory", 0.01 if i % 2 == 0 else 0.99)
        receiver.receive(field, "herbivory")
        receiver.defense_readiness = 0.0
        field.set(0, "herbivory", 0.0)

    trust_H = receiver.trust_model.trust("H", "herbivory")
    trust_L = receiver.trust_model.trust("L", "herbivory")
    assert trust_H > trust_L + 0.2, \
        f"trust not separated: H={trust_H:.3f} L={trust_L:.3f}"

    # Honest signal
    receiver.defense_readiness = 0.0
    honest.emit(field, "herbivory", 0.5)
    sensed_H = receiver.receive(field, "herbivory")
    field.set(0, "herbivory", 0.0)

    # Liar signal (same magnitude!)
    receiver.defense_readiness = 0.0
    liar.emit(field, "herbivory", 0.5)
    sensed_L = receiver.receive(field, "herbivory")

    assert sensed_H > sensed_L + 0.10, \
        f"effective signals not separated: H={sensed_H:.3f} L={sensed_L:.3f}"
    assert sensed_H > 0.30, f"H didn't cross threshold: {sensed_H:.3f}"
    assert sensed_L < 0.30, f"L crossed threshold: {sensed_L:.3f}"
    print(f"  PASS honest vs liar       H={sensed_H:.3f} (triggers)  L={sensed_L:.3f} (doesn't)  "
          f"trust H={trust_H:.2f} L={trust_L:.2f}")


def test_effective_signal_trust_weighted():
    """sense() applies trust multiplier to delivered signal."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    tm = TrustModel(initial_trust=0.5)
    receiver = TrustAwareEndpoint("R", [0], "tomato", trust_model=tm)
    sender = TrustAwareEndpoint("S", [0], "tomato")
    receiver.attach(my); sender.attach(my)
    tm.trust_scores[("S", "herbivory")] = 0.25   # force low trust
    sender.emit(field, "herbivory", 0.8)
    sensed = receiver.sense(field, "herbivory")
    # 0.8 * 0.25 = 0.2
    assert abs(sensed - 0.2) < 1e-9, f"sensed={sensed}"
    print(f"  PASS effective signal     0.8 * 0.25 = {sensed:.3f}")


def test_no_trust_model_fallback():
    """TrustAwareEndpoint without trust_model behaves like PlantEndpoint."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    sender = TrustAwareEndpoint("H", [0], "tomato")
    receiver = TrustAwareEndpoint("R", [0], "tomato", trust_model=None)
    sender.attach(my); receiver.attach(my)
    sender.emit(field, "herbivory", 0.5)
    sensed = receiver.sense(field, "herbivory")
    assert abs(sensed - 0.5) < 1e-9
    print(f"  PASS no trust fallback    sensed={sensed:.3f}")


def test_substrate_unchanged():
    """Attaching and emitting doesn't modify Bricks 1-13."""
    my = _mini_substrate(3)
    agents_before = list(my.agents)
    tree_before = dict(my.tree)
    field = ProvenanceSignalField(my, diffusion_rate=0.3, default_decay=0.0)
    tm = TrustModel()
    h = TrustAwareEndpoint("H", [0], "tomato", trust_model=tm)
    r = TrustAwareEndpoint("R", [2], "tomato", trust_model=tm)
    h.attach(my); r.attach(my)
    h.emit(field, "herbivory", 0.5)
    for _ in range(10):
        field.step(dt=1.0)
    r.receive(field, "herbivory")
    assert my.agents == agents_before
    assert my.tree == tree_before
    print("  PASS substrate unchanged")


def test_interface_consistent():
    """Expected methods present on all Brick 16 classes."""
    my = _mini_substrate(2)
    field = ProvenanceSignalField(my)
    for m in ("delivered_from", "add_from", "get_from", "get", "add", "set"):
        assert hasattr(field, m) and callable(getattr(field, m))
    tm = TrustModel()
    for m in ("observe", "trust", "step"):
        assert hasattr(tm, m) and callable(getattr(tm, m))
    ep = TrustAwareEndpoint("E", [0], "tomato", trust_model=tm)
    for m in ("emit", "sense", "receive"):
        assert hasattr(ep, m) and callable(getattr(ep, m))
    print("  PASS interface consistent")


def test_determinism():
    """Same sequence -> same trust, same effective signal."""
    def run():
        np.random.seed(0)
        my = _mini_substrate(1)
        field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
        r = TrustAwareEndpoint("R", [0], "tomato", trust_model=TrustModel())
        h = TrustAwareEndpoint("H", [0], "tomato")
        l = TrustAwareEndpoint("L", [0], "tomato")
        r.attach(my); h.attach(my); l.attach(my)
        for i in range(10):
            h.emit(field, "herbivory", 0.5)
            l.emit(field, "herbivory", 0.01 if i % 2 == 0 else 0.99)
            r.receive(field, "herbivory")
            field.set(0, "herbivory", 0.0)
        return (r.trust_model.trust("H", "herbivory"),
                r.trust_model.trust("L", "herbivory"))
    h1, l1 = run()
    h2, l2 = run()
    assert abs(h1 - h2) < 1e-12 and abs(l1 - l2) < 1e-12
    print(f"  PASS determinism          H={h1:.3f} L={l1:.3f}")


def run_all_tests():
    print("=" * 72)
    print(" Brick 16 — Trust & Cost Validation")
    print("=" * 72)
    test_provenance_tracks_sender()
    test_provenance_unknown_bucket()
    test_provenance_two_senders()
    test_provenance_propagates_and_attributes()
    test_provenance_conserves()
    test_trust_initial()
    test_trust_grows_consistent()
    test_trust_drops_inconsistent()
    test_trust_decays()
    test_honest_vs_liar_defense()
    test_effective_signal_trust_weighted()
    test_no_trust_model_fallback()
    test_substrate_unchanged()
    test_interface_consistent()
    test_determinism()
    print("=" * 72)
    print(" All tests passed.")
    print("=" * 72)


# ============================================================
# Demo
# ============================================================

def demo():
    """Train an honest sender and a liar; watch trust diverge;
    then have both send identical signal and see defense respond
    differently."""
    my = _mini_substrate(1)
    field = ProvenanceSignalField(my, diffusion_rate=0.0, default_decay=0.0)
    receiver = TrustAwareEndpoint("R", [0], "tomato",
                                   trust_model=TrustModel())
    honest = TrustAwareEndpoint("H", [0], "tomato")
    liar = TrustAwareEndpoint("L", [0], "tomato")
    receiver.attach(my); honest.attach(my); liar.attach(my)

    trust_H_hist, trust_L_hist = [], []
    for i in range(15):
        honest.emit(field, "herbivory", 0.5)
        liar.emit(field, "herbivory", 0.01 if i % 2 == 0 else 0.99)
        receiver.receive(field, "herbivory")
        receiver.defense_readiness = 0.0
        field.set(0, "herbivory", 0.0)
        trust_H_hist.append(receiver.trust_model.trust("H", "herbivory"))
        trust_L_hist.append(receiver.trust_model.trust("L", "herbivory"))

    fig, ax = plt.subplots(figsize=(10, 5))
    xs = list(range(len(trust_H_hist)))
    ax.plot(xs, trust_H_hist, "o-", color="seagreen", lw=2,
            label="honest (consistent 0.5)")
    ax.plot(xs, trust_L_hist, "s-", color="firebrick", lw=2,
            label="liar (alternating 0.01 / 0.99)")
    ax.axhline(0.5, ls=":", color="gray", label="initial trust")
    ax.set_xlabel("training round")
    ax.set_ylabel("trust score")
    ax.legend()
    ax.grid(alpha=0.3)
    ax.set_title(
        f"Brick 16 — Trust divergence  "
        f"(final H={trust_H_hist[-1]:.2f}, L={trust_L_hist[-1]:.2f})")
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    run_all_tests()
    # demo()   # uncomment to visualize
