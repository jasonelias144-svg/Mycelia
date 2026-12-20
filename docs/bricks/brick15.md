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
```

Design decisions

Decision Rationale
Snapshot-then-apply propagation Same discipline as Brick 5: all fluxes computed from pre-step concentrations, then applied symmetrically. Order-independent results
effective_rate = min(α·w, 0.5) Stability cap: no overshoot even for high conductance. For a single edge, r=0.5 gives perfect equalization in one step; r>0.5 would oscillate. Saturation at 0.5 is physically sensible — no faster than 1 edge per step
Per-node outflow scaling If a node's outgoing fluxes sum to > its concentration, scale all outgoing by conc/total_out. Prevents negative concentrations when multiple high-w edges diverge from one node
Per-channel decay, propagation shared Decay is per-channel (decay_rates dict); propagation rate is uniform (one diffusion_rate). Channels differ in how fast they fade, not in how fast they spread. Good first cut
Read-only substrate SignalField never modifies mycelium.* or transport.*. Substrate introspection is via _edges(), _live_ids(), _edge_weight() — all read-only
Drop-in for SignalRegisters Same 5 methods. Endpoints from Brick 14 work unchanged. Verified by test_interface_compatible_with_registers and test_full_endpoint_scenario
Dead agents excluded _edges() filter + live set means dead agents don't propagate. Their signal still decays via _decay (harmless)
Tree fallback For Mycelium (Brick 4) without transport, _edges() walks tree directly. For MyceliumForager variants, uses transport._edges() (which includes cross-edges from Brick 11). Works across all variants
Uniform fallback for conductance If substrate transport lacks edge_conductance (Brick 5), returns 1.0. Enables mixing protocols with any substrate generation

Validation

Test Proves
test_single_node_no_propagation No edges → no spread (just decay)
test_propagation_along_edge Signal reaches node 1 in ≤5 steps
test_propagation_conserves_signal With decay=0, total = 1.000000 across 10 steps
test_per_channel_decay_rates Herbivory decay 0.5 → ~0.03 in 5 steps; quorum decay 0.05 → ~0.77
test_conductance_affects_speed w=5 (r=0.5 saturated) delivers 0.125 at node 3; w=0.5 (r=0.1) delivers only 0.001 — 125× difference
test_endpoints_communicate_across_roots Boundary flip: endpoints at nodes 0 and 4 now communicate (sensed > 0.05)
test_latency_scales_with_path_length 5-edge chain takes longer than 2-edge chain to reach threshold
test_loop_graph_conserves_signal With cross-edge 1-2 (Brick 11 loop), total still conserved and nodes equalize
test_interface_compatible_with_registers Drop-in replacement for SignalRegisters
test_substrate_unchanged mycelium.agents, tree, transport.conductance all identical before/after 20 steps of propagation
test_dead_agent_blocks_propagation Kill node 1 (middle), node 2 gets ~0 signal
test_multiple_channels_independent Different decay rates → channels diverge after propagation
test_determinism Same seed → same total
test_interface_exposes_expected All expected methods present
test_full_endpoint_scenario Full pipeline: emitter → propagation → receiver senses → defense raised

Key architectural properties guaranteed by the tests:

· The substrate is genuinely read-only. test_substrate_unchanged
  is the invariant: SignalField.step() is additive-only.
· Propagation conserves signal (modulo decay) — a physical
  invariant that would break with a sloppy diffusion implementation.
· Conductance matters. 125× speed difference between w=5 and
  w=0.5 confirms the Fricker arc topology directly affects signal
  delivery.  This is the first cross-layer coupling in the
  architecture.
· The Brick 14 boundary is cleanly flipped. Endpoints at
  different roots now communicate.  This test would fail under
  SignalRegisters (Brick 14) — it's the specific behavioral change
  Brick 15 introduces.

Composition hooks

Downstream: Brick 16 (Trust & Cost) will enrich signals with
metadata — path length, accumulated conductance, sender identity —
which requires access to the propagation history.  The natural hook:
SignalField._propagate() can record (source, target, channel, flux, path_properties)
into a delivery_log that Brick 16 reads.

Upstream: SignalField consumes substrate.transport._edges(),
_live_ids(), _edge_conductance().  No substrate is modified.
Works with any forager variant (Bricks 7, 10, 11, 12).

Cross-brick interactions now enabled:

· Brick 10 (adaptive conductance) → signal delivery speed varies with learned conductance
· Brick 11 (loops) → parallel paths carry signal redundantly; fastest path wins
· Brick 12 (pruning) → pruned edges stop carrying signal; signals must reroute
· Brick 13 (edge damage) → broken edges block signals; communication degrades under attack
· Brick 8 (agent damage) → dead agents disconnect; signal field fragments

Experiments

1. demo() — two panels:
   · Left: heatmap of signal concentration across the 6-node chain at
     t ∈ {0, 2, 4, 8, 15}. Shows a diffusion wave.
   · Right: arrival time vs node index for w=4 (darkorange) vs
     w=0.5 (steelblue).  The high-w curve climbs slowly (all nodes
     arrive nearly simultaneously — saturated propagation); the
     low-w curve climbs steeply (each edge costs ~5 steps).
2. Run on a real grown substrate — build PruningMyceliumForager
   (Bricks 1–12), grow for 300 steps, freeze, then run SignalField
   with endpoints.  Watch signal race down the high-conductance
   "trunk" and trickle along peripheral edges.  This is the
   Fricker arc made visible as a protocol phenomenon.
3. Break an edge (Brick 13) mid-propagation. Signal now has to
   route around. Compare arrival time before/after. Quantifies
   "resilience of communication" — a protocol-level robustness metric.
4. Set decay_rates={"herbivory": 0.7, "quorum": 0.005}. Herbivory
   signals become short-range (decay before propagating far); quorum
   signals become long-range (persist across the colony). This mimics
   real biology where volatile signals are local and structural
   signals are global.
5. Measure signal-to-noise ratio. Add a background "noise" channel
   with random perturbations, then measure the receiver's signal
   quality. This will be a natural benchmark for Brick 16's trust
   model.
