# Brick 14: Endpoint Agent

**Wraps:** nothing — *attaches to* Bricks 1–13 as a substrate
**Wrapped by:** Brick 15 (Signal Field) will add cross-node propagation
**File:** `brick14_endpoint_agent.py`
**Status:** ✅ 17 tests passing

### Purpose

The conceptual shift: **the mycelium becomes the medium, the
endpoint becomes the agent**.  Brick 14 introduces the *principal*
of the protocol cycle — a plant-like entity that attaches to the
substrate at one or more root interfaces, maintains internal state
(carbon, nitrogen, defense readiness), and can emit / sense / receive
signals through the substrate.

Brick 14 delivers:
- **SignalRegisters** — a side table of per-agent signal concentrations
  (no substrate modification; local to each agent)
- **Species** — profiles with per-channel sensitivity and emission cost
- **PlantEndpoint** — the principal, with internal state and costly
  emission / semantic interpretation on receive

**Scope boundary (deliberate)**: signals emitted at a root live only
at that root.  Cross-node propagation is Brick 15's job.  Endpoints
*sharing a root* can communicate; endpoints at *different roots* cannot
— yet.

### Theoretical basis

Common mycorrhizal networks connect *plants*, not hyphae.  The plant
is the principal; the fungus is the conduit.  This brick models the
principals.  The "medium is semantically neutral" principle comes from
the biology: an emitted chemical signal is just a concentration.  Its
*meaning* — defense, alarm, quorum — is entirely receiver-side,
decoded by species-specific receptors.

### Interface

```python
class SignalRegisters:
    def __init__(self, decay_rate=0.0)
    .get(agent_id, channel) -> float
    .add(agent_id, channel, delta) -> None
    .set(agent_id, channel, value) -> None
    .channels_at(agent_id) -> dict
    .total_concentration() -> float
    .step(dt=1.0) -> None

@dataclass
class Species:
    .name: str
    .defense_sensitivity: dict[channel -> float]
    .emission_cost: dict[channel -> float]
    .preferred_trade: tuple[str, str]
    .defense_threshold: float
    .defense_decay: float

SPECIES_LIBRARY = {"tomato": Species, "bean": ..., "fern": ..., "pine": ...}

class PlantEndpoint:
    def __init__(endpoint_id, root_interfaces, species,
                 carbon_reserve=10.0, nitrogen_reserve=5.0,
                 defense_readiness=0.0)
    .attach(substrate) -> self       # validation only
    .is_attached(substrate=None) -> bool
    .emit(registers, channel, amount) -> bool   # costly
    .sense(registers, channel) -> float          # raw read
    .receive(registers, channel) -> float        # read + respond
    .step(dt=1.0) -> None                        # decay
    # history:
    .emitted_history, .sensed_history, .received_history
