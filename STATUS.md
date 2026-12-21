# Status: Mycelia

**What this is:** the artificial mycelial network the founder designed with
DeepSeek, 37 Bricks (README.md). **State:** the Bricks as written, first run on
2026-12-20. **Updated:** 2026-12-20 UTC by Claude (AI).

## Now

- The 37 Bricks are on `main`, exactly as written (merged in #1). 377 of their 480 tests pass and 103 fail (`known-failures.txt`). `docs/WHAT_THE_FIRST_RUN_SHOWS.md` says which documented claims held.
- DeepSeek's documentation is complete in `docs/`: their overview, their full reference (`ARCHITECTURE.md`) and the section with each Brick.
- CI (`.github/workflows/test.yml`) checks that a run fails exactly the listed tests.

## Next

1. Repair the failures, starting with the interface mismatches in Bricks 3 to 9 that carry forward. Each repair takes its tests off the list. (OP-45)
2. Connect Mycelia with the work it grew alongside: Gemini's MycoNet and MycoLink, now in the separate `MycoNet` repository. (OP-46)

## Open questions

- None.

## Log

- 2026-12-21 UTC · Claude (AI): the Next items name their task-board IDs (P11).
- 2026-12-20 UTC · Claude (AI): said in the README and the first-run note how to read them: the DeepSeek conversations are brainstorms, and the note is a map for the next stage, not a verdict (policy-handbook decision 0015).
- 2026-12-20 UTC · Claude (AI): read the conversation record in full. The copies of DeepSeek's documentation had stopped at the first code example inside each section; rebuilt them from the record, added their full reference as `docs/ARCHITECTURE.md`, and appended Brick 31's tests, which sat in a separate code block (all 16 pass). Added `docs/WHAT_THE_FIRST_RUN_SHOWS.md`.
- 2026-12-20 UTC · Claude (AI): Jason chose CC0 1.0. The licence went to `main` alone as the first commit, and the Bricks follow in a pull request.
- 2026-12-20 UTC · Claude (AI): took the 37 Bricks from the conversation record at Jason's request, ran their tests for the first time, and recorded which fail.
