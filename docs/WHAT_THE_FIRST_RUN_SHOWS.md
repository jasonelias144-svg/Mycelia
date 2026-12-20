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
