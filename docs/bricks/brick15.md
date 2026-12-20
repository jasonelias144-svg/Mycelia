# Brick 15: Signal Field

**Wraps:** Brick 14 (extends SignalRegisters to a field); attaches to Bricks 1–13 as substrate
**Wrapped by:** Brick 16 (Trust & Cost) will attach to signal metadata
**File:** `brick15_signal_field.py`
**Status:** ✅ 15 tests passing

### Purpose

Turn `SignalRegisters` (Brick 14) into a propagating **field**.
Signals now diffuse along the substrate graph — every edge in
`transport._edges()` (Bricks 5, 10, 11, 12) carries signal at a
rate proportional to its **conductance**.  Per-channel decay.

The boundary case from Brick 14 flips: endpoints at *different* roots
now communicate via the substrate.  Substrate state is **read-only**
— `SignalField` never touches `mycelium.agents`, `tree`,
`conductance`, or `cross_edges`.

### Theoretical basis

**Six candidate CMN pathways** — Brick 14 abstracted the *carrier*
(semantically neutral signal); Brick 15 adds the *transport*.  The
"active fungal transport" pathway is the closest analog: signals
move through the network at a rate determined by the network's
material properties.

**Cross-layer coupling** — this is the first brick where the Fricker
arc's topology (Bricks 10–12: conductance, loops, pruning) affects
the protocol layer.  A signal sent across a high-conductance
shortcut arrives faster than one sent across an ordinary path.
The network is no longer just a *relay* — it's a *medium with
its own physics*.

### Interface

```python
class SignalField:
    def __init__(self, substrate, *, diffusion_rate=0.2,
                 decay_rates=None, default_decay=0.05,
                 max_effective_rate=0.5)
    # SignalRegisters-compatible interface:
    .get(agent_id, channel) -> float
    .add(agent_id, channel, delta) -> None
    .set(agent_id, channel, value) -> None
    .channels_at(agent_id) -> dict
    .total_concentration() -> float
    # Dynamic:
    .step(dt=1.0) -> None    # propagate + decay
