# Status: Mycelia

**What this is:** the artificial mycelial network the founder designed with
DeepSeek, 37 Bricks (README.md). **State:** the Bricks as written, first run on
2026-12-20, with three small repairs on 2026-12-25. **Updated:** 2026-12-25 UTC
by Claude (AI).

## Now

- The 37 Bricks are on `main` as written (merged in #1), apart from three small repairs in Bricks 5, 6 and 11 (OP-45), each marked in the code. 410 of their 480 tests pass and 70 fail (`known-failures.txt`). `docs/WHAT_THE_FIRST_RUN_SHOWS.md` says which documented claims held, and what changed after the repairs.
- DeepSeek's documentation is complete in `docs/`: their overview, their full reference (`ARCHITECTURE.md`) and the section with each Brick.
- CI (`.github/workflows/test.yml`) checks that a run fails exactly the listed tests.

## Next

1. Repair the interface mismatches still left: the 3D fields don't take a `z` (18 failures: 17 in `add_gaussian`, 1 in `consume`), a `Mycelium` is unpacked as a tuple (11), `PlantEndpoint` is given `roots` (11), a Brick 23 test helper has no `step` (2), and one test each for Brick 13's `reinforcement` argument, Brick 15's `cross_edges` and Brick 36's `active_hazards`. Each repair takes its tests off the list. Of the 7 failures left in Bricks 3 to 9, three are claims that don't hold at their settings (Bricks 3, 4 and 6); Brick 7's test can't pass as written (it alternates two runs on one random stream, and the façade differs only by a default rate and a stray random draw); and Brick 9's three need a task the colony can finish (a closer start, or food on the way) before they test anything.
2. Connect Mycelia with the work it grew alongside: Gemini's MycoNet and MycoLink, now in the separate `MycoNet` repository. (OP-46)

## Open questions

- None.

## Log

- 2026-12-25 UTC · Claude (AI): OP-45 merged (#5, `ae5ecfb`) after four independent reviews; the fourth review's three wording notes (Brick 7's closing sentence, when Brick 9's agent stops, a wrap) followed.
- 2026-12-25 UTC · Claude (AI): OP-45. Repaired the interface mismatches in Bricks 3 to 9: Brick 6 wraps the sensing on the `HyphalAgent` inside each Brick 3 `StructuralMemory`, and the test builders in Bricks 5 and 11 give the colony a copy of the test's list. 33 tests now pass (410 of 480), with no new failure; Brick 8 passes all 9. Corrected the first-run note (every first-run failure in Bricks 8, 9 and 22, and three single claims, in Bricks 6, 11 and 13, had never run) and the README's first-run counts (17, 75 and 28, not 16, 74 and 29). Recorded what the 7 failures left in Bricks 3 to 9 show, after its independent reviews corrected my readings of Bricks 7 and 9.
- 2026-12-21 UTC · Claude (AI): the Next items name their task-board IDs (P11).
- 2026-12-20 UTC · Claude (AI): said in the README and the first-run note how to read them: the DeepSeek conversations are brainstorms, and the note is a map for the next stage, not a verdict (policy-handbook decision 0015).
- 2026-12-20 UTC · Claude (AI): read the conversation record in full. The copies of DeepSeek's documentation had stopped at the first code example inside each section; rebuilt them from the record, added their full reference as `docs/ARCHITECTURE.md`, and appended Brick 31's tests, which sat in a separate code block (all 16 pass). Added `docs/WHAT_THE_FIRST_RUN_SHOWS.md`.
- 2026-12-20 UTC · Claude (AI): Jason chose CC0 1.0. The licence went to `main` alone as the first commit, and the Bricks follow in a pull request.
- 2026-12-20 UTC · Claude (AI): took the 37 Bricks from the conversation record at Jason's request, ran their tests for the first time, and recorded which fail.
