# What the first run shows

DeepSeek wrote the 37 Bricks without running them. Their last reply before the
documentation says so plainly: "none of this code has ever been executed. I
wrote it, reasoned about what it would do, and predicted the test outputs — but
no Python interpreter ran during our conversation." So every "PASS" line and
every figure in `docs/` (for example "482 tests", "64+ emergent properties", or
"spore d=13.9 vs fresh d=42.1") is a prediction.

This note records which of those predictions held when the code first ran here,
on Python 3.11 with `requirements.txt`, on 2026-12-20. Claude (AI) ran it and
wrote this note.

**How to read it.** The founder uses his conversations with DeepSeek as
brainstorms. Ideas are followed freely and with confident encouragement, and
"whatever code that comes out is already an added bonus"; structure comes
later, when Gemini, ChatGPT, Codex and Claude take the records up
([policy-handbook decision 0015](https://github.com/jasonelias144-svg/policy-handbook/blob/main/decisions/0015-from-brainstorm-to-repository.md)).
So this note is not a verdict on the brainstorm. It is a map for that next
stage: which Bricks already work and can be built on, which need real work,
and which claims were never measured.

**Update, 2026-12-25.** After three small repairs since this first run (OP-45),
33 more tests pass, so the picture for Bricks 5 to 13 has changed. The
sections below record the first run as it was; "After the first repairs" at
the end says what changed, and corrects what this note got wrong: many of the
failures it lists, all of those in Bricks 8, 9 and 22 among them, had never
run.

## By cycle

| Bricks | Cycle | Tests that pass |
|---|---|---:|
| 1–6 | Growth | 43 of 51 |
| 7–13 | Maintenance | 39 of 74 |
| 14–22 | Communication | 100 of 120 |
| 23–26 | Clusters | 48 of 53 |
| 27–30 | Spores and evolution | 42 of 58 |
| 31–35 | Environment and control console | 93 of 93 |
| 36–37 | 3D | 12 of 31 |
| **All** | | **377 of 480** |

`known-failures.txt` names every failing test, and the README groups the
failures by cause.

## What held

- **The world and its console (Bricks 31–35).** Several resources, terrain and
  barriers, seasons and regeneration, hazards, and the control console with one
  time-scale setting all pass every test. This is the most dependable part of
  Mycelia.
- **Spores carry what an agent learned (Brick 27).** A spore-born agent with its
  parent's bias gets closer to the source than a fresh agent, as predicted.
- **Cluster quorum (Brick 26)** and **cluster trade (Brick 25)** pass every
  test. So do **endpoints (Brick 14)** and **trust and cost (Brick 16)**,
  including the honest-versus-liar test.
- **Selection on a simple score (Brick 29).** When fitness is just one bias
  value, selection raises it, as predicted.

## What did not

- **Damage and healing (Brick 8)** fails all 9 tests, including the claim that
  the full stack recovers. **Network-scale learning (Brick 9)** fails all 7.
  **Damage with quorum (Brick 22)** fails all 11.
- **Evolution in a real simulation (Brick 29).** A high-bias and a low-bias
  spore get exactly the same fitness (−46.8 each), so the simulation's fitness
  doesn't respond to bias at all. And parents are never removed, so a
  population of 20 grows to 120. So the "phylogenetic learning" result is not
  supported.
- **Trust inheritance (Brick 30)** never ran. 11 of its 15 tests fail as soon
  as they build an endpoint, because they give `PlantEndpoint` a `roots`
  argument it doesn't take.
- **3D (Bricks 36–37)** mostly never ran. 3D sources can't be placed, because
  the 3D fields don't accept a `z` in `add_gaussian` or `consume`. So the 3D
  navigation results were never measured either.
- Several single claims fail: a straighter path in a noisy field (Brick 6),
  loops growing over time (Brick 11), weighted damage beating uniform damage
  (Brick 13), and emergent collective defence (Brick 18).

## After the first repairs (2026-12-25)

Claude (AI) made three repairs, each marked in the code with a "Repair
(Claude, 2026-12-25)" comment. None changes a test's assertion or a claim.

- **Brick 6** wrapped `sense_gradient` on the agents of the transport layer.
  Those agents are Brick 3 `StructuralMemory` wrappers, and Brick 3 installs
  its sensing on the `HyphalAgent` inside. Brick 6 now wraps that one. This
  was the mismatch the README counts 36 failures for; 31 of them now pass.
- **Bricks 5 and 11:** a test builder gave the colony the test's own list of
  agents, so removing an agent from the colony also removed it from the test's
  list, and the test then failed with an `IndexError`. Each now gives the
  colony a copy.

With these, 410 of the 480 tests pass, on Python 3.11:

| Bricks | Cycle | First run | Now |
|---|---|---:|---:|
| 1–6 | Growth | 43 | 47 of 51 |
| 7–13 | Maintenance | 39 | 68 of 74 |
| 14–22 | Communication | 100 | 100 of 120 |
| 23–26 | Clusters | 48 | 48 of 53 |
| 27–30 | Spores and evolution | 42 | 42 of 58 |
| 31–35 | Environment and control console | 93 | 93 of 93 |
| 36–37 | 3D | 12 | 12 of 31 |
| **All** | | **377** | **410 of 480** |

What changed:

- **Damage and healing (Brick 8) now passes all 9 tests,** including the
  claims that the full stack recovers from damage and that a colony with
  branching frozen at the moment of damage doesn't. **Brick 7** passes 8 of 9.
- **Loops grow over time (Brick 11)** now passes, but the evidence is weak.
  The test asks only for alpha above 0.05. After its 400 steps the 80 live
  agents have 79 tree links and 2,966 cross-links, 3,045 links of the 3,160
  that any two of them could have. So the network is almost complete, and alpha
  is 19.1, far outside the 0 to 1 range the formula has for a planar network.
- **Correction:** many failures listed above never reached their claims, so
  they were untested, not failed. "Fails all 9" for Brick 8 and "fails all 7"
  for Brick 9 mean that every one of those tests stopped at the
  `sense_gradient` mismatch; Brick 8 now passes 9 of 9, and Brick 9 4 of 7.
  "Fails all 11" for Brick 22 means every one stops where a `Mycelium` is
  unpacked as a tuple, which is still to repair. Of the single claims listed
  as failed, three had never run either. Brick 6's straighter path (now runs,
  and fails: see below) and Brick 11's loops (now pass) stopped at
  `sense_gradient`. Brick 13's "weighted damage beating uniform damage" still
  stops with a `TypeError`, because it gives Brick 10's
  `AdaptiveTransportLayer` a `reinforcement` argument it doesn't take; that
  is still to repair. Brick 18's emergent collective defence did run, and
  fails.
- **Brick 23's** `test_cluster_in_grown_colony` also stopped at the
  `sense_gradient` mismatch. It now runs, and fails: no clusters form in the
  grown colony.

What is left in Bricks 3 to 9 (7 tests): three claims that don't hold at
their settings, a test that can't pass as written, and three tests whose task
can't be finished.

- **Directional regrowth (Brick 3):** a trained agent ends at a mean y of
  30.8 over five noisy fields, and a fresh one at 30.9. The test needs the
  trained agent ahead by more than 1. Not supported.
- **Growth in a rich field (Brick 4):** the agent is in surplus for all 200
  steps, but its strongest directional bias reaches 0.29, just under the 0.30
  that branching needs, so it never branches. The claim fails at these
  settings.
- **A straighter path in a noisy field (Brick 6):** the path's straightness
  (distance covered over path length) is 0.303 with the emulator and 0.352
  without; the test needs 15% more with it. Not supported: the path was less
  straight.
- **The façade is a pure wrapper (Brick 7):** the test can't pass as
  written. It steps the plain agent and the façade alternately on one shared
  random stream, so their noise differs from the first step. Run one after the
  other from the same seed, they still end apart, at (58.41, 53.68) and
  (58.30, 53.84), because Brick 4 draws a random number whenever an agent
  passes its other branching conditions, even when the branching probability
  is 0 (9 times here, at steps 87 to 95), which shifts the shared stream.
  Their energy also differs from step 1 (0.889100 against 0.889148), because
  the plain agent's default consumption rate is 0.005 and the façade's 0.004;
  that changes no position. With both removed, the two sequential runs are
  identical. So the test fails because of that stray draw and its own
  design, not behaviour: the façade wraps the same mechanics. The different
  default rate is a separate difference, which the test doesn't check.
- **Learning and damage (Brick 9, 3 tests):** untested rather than refuted.
  Every trial times out at 300 steps without coming within 5 units of the
  source, so both sides of each comparison are 300, and the tests can't tell
  learning from no learning. The colony does follow the gradient. In seed 0's
  first trial its agent, starting at (10, 10), turns to the source's bearing,
  about 0.81 radians, and closes from 99.0 to 73.4 units. Then its energy
  runs low (0.165 after 50 steps), and it stops after 58 steps, its energy
  reaching 0 after 77: its starting energy carries it 26 units, and coming
  within 5 units of the source needs 94. With
  its sensing switched off, it heads off at 0.10 radians instead. In the
  second trial (seeds 0 to 2) it starts with no energy, doesn't move, and dies
  at its 116th step. In both damage tests the colony is already gone after
  training (population 1, 0, 0 over the three training trials, for seeds 0 to
  2), so the damage falls on nothing. A task the colony can finish, with a
  closer start or food on the way, would test the claims.

## Claims about novelty

The documentation calls the mix of Darwinian and Lamarckian inheritance "a
genuinely novel capability for an artificial life architecture". Lamarckian
evolution has been studied in artificial life and evolutionary computation for
decades (Ackley and Littman's "A Case Study of Lamarckian Evolution", 1994, is
one early example). What may be new here is the particular combination with
trust and clusters, and that has not run yet.

## Using this

The failing tests are the repair list. A repair takes its tests off
`known-failures.txt` in the same change (AGENTS.md). Until a claim's test
passes, cite it as DeepSeek's prediction, not as a result.
