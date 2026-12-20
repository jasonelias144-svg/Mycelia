# Brick 9: Network-Scale Learning

**Wraps:** Brick 8 (experiment layer over Brick 7)
**Wrapped by:** nothing (analysis layer)
**File:** `brick9_network_scale_learning.py`
**Status:** ✅ 7 tests passing

### Purpose

Answer the question Brick 8 left open: **does the colony learn, or
do only the agents within it?**

Method: fixed task (same source, same start) repeated across trials
under three memory regimes that differ *only* in memory — `fresh`
(rebuild colony each trial), `reset_memory` (structure persists,
memory wiped), and `persistent` (structure and memory both persist).

The cleanest comparison is `persistent` vs `reset_memory` at trial 2+:
identical colony, identical population, identical positions — **only
memory differs**. If persistent is faster, network-scale learning is
real.

### Theoretical basis

Not a Šekrst criterion directly. This brick tests whether Bricks 3+4+5
interacting produces knowledge *at the population level* — a
distributed, wounded-but-not-lost form of memory. The paper describes
fungi as having "minimal cognition"; Brick 9 asks whether our
six-brick system has *enough* cognition for the knowledge to be
network-distributed rather than concentrated in any one tip.

The two damage tests extend this: if learning survives damage, the
knowledge was distributed; if damage destroys learning, it was
concentrated.

### Interface

```python
# Teleport + memory-reset helpers
_teleport_colony(forager, new_center, bounds=(1, 99))
_reset_memory(forager)

# Main experiment class
LearningExperiment(source, start, n_trials, trial_steps, hit_threshold,
                   branch_prob, bias_threshold, max_population)
    .run(regime, return_forager=False, seed=0)
        # regime: "fresh" | "reset_memory" | "persistent"
        # returns list[dict] with per-trial metrics

# Sweep + damage
run_learning_curve(source, start, n_trials, trial_steps, seeds, regimes)
run_learning_then_damage(source, start, n_train_trials, trial_steps,
                         damage_fraction, seed, apply_damage,
                         reset_before_damage)
visualize_learning_curves(curves)
