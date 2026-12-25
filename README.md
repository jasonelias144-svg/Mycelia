# Mycelia

An artificial mycelial network, built one Brick at a time.

The founder designed it with DeepSeek in the conversation
`014-06-00-DPSK-Mycelia` (December 2026). They started from Kristina Šekrst's
paper "Fungal Memory and Minimal Cognition" (Topics in Cognitive Science) and
later papers. DeepSeek wrote the code and named the repository. Each Brick is
one Python file. It wraps the Bricks before it, and carries its own tests.

| Bricks | What they add |
|---|---|
| 1–7 | A hyphal tip that senses and climbs a nutrient gradient; energy and integrity kept in a viability band; structural memory; branching; transport along the network; a Spitzenkörper-like steering centre; the assembled baseline |
| 8–13 | Damage and healing; learning at network scale; adaptive transport; anastomosis (hyphae fusing); pruning and recycling; length- and thickness-dependent damage |
| 14–22 | Plants as endpoints; a signal field; trust and the cost of trading; resource exchange; collective response; multi-species quorum; trust-gated trade; quorum amplification; damage with quorum |
| 23–30 | Equipotential substrate clusters; cluster-level signals, trade and quorum; spore dispersal and serialization; cluster spores; selection and evolution; the protocol serialized |
| 31–37 | The world: several resources, terrain and barriers, time, hazards, a control console, 3D fields and a 3D agent |

The founder's definition, from the conversation: a Brick is meant "in the
general form as independent functional unit with its own set of tests and
capacity to combine with the other Bricks, keeping each units functionality and
test ability separate."

The documentation DeepSeek wrote alongside is in [`docs/`](docs/):

- [`docs/MYCELIUM.md`](docs/MYCELIUM.md): their overview (the README they wrote
  for the repository).
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): their full reference, with
  every Brick, the emergent properties, the known limitations and a roadmap.
- `docs/bricks/`: the section they wrote with each Brick (Bricks 1 to 7 in one
  file).
- [`docs/WHAT_THE_FIRST_RUN_SHOWS.md`](docs/WHAT_THE_FIRST_RUN_SHOWS.md): which
  of the documented claims held when the code first ran.

In the record, the overview and the per-Brick sections lose their Markdown
formatting after their first code example: some headings and tables appear as
plain lines. They are kept as recorded.

## State: as written, partly working

The Bricks are kept as DeepSeek wrote them in the conversation, apart from
three small repairs (below), each marked in the code. Nobody
ran them during the conversation; DeepSeek's documentation gives test counts
("✅ 7 tests passing") that were never measured. That fits how the founder
works with DeepSeek: the conversations are brainstorms, and the code that
comes out of them is a bonus, to be given structure later
([decision 0015](https://github.com/jasonelias144-svg/policy-handbook/blob/main/decisions/0015-from-brainstorm-to-repository.md)).
Run here for the first time, on Python 3.11:

- **377 of their 480 tests pass, and 103 fail.** (Brick 31's 16 tests were
  in a separate code block in the conversation; they are now appended to its
  file, as DeepSeek asked, and all pass.)
- Failures fall in 26 of the 37 Bricks, from 1 to 13 tests each.
- **Four interface mismatches cause 75 of them,** each carried forward through
  the Bricks that wrap the one at fault:

  | Failures | Mismatch |
  |---:|---|
  | 36 | Later Bricks call `sense_gradient` on Brick 3's `StructuralMemory`, which doesn't pass it through |
  | 17 | The 3D Bricks give `MultiResourceField.add_gaussian` a `z` it doesn't take |
  | 11 | A `Mycelium` is unpacked as if it were a tuple |
  | 11 | `PlantEndpoint` is given a `roots` argument it doesn't take |

- The other 28: 20 assertions about behaviour or numbers, two `IndexError`s,
  two calls to a `step` that a Brick 23 test helper doesn't have, and four
  more interface errors, one test each (Brick 13 gives Brick 10's transport a
  `reinforcement` argument; Brick 15 reads a `cross_edges` that transport
  lacks; Brick 36 reads an `active_hazards` its 3D hazard field lacks; Brick
  37 gives `TerrainField.consume` a `z`).

(These first-run counts were corrected on 2026-12-25: the first version
said 16, 74 and 29, "an `IndexError`" and "a missing `step`" (there are two
of each), and left out the four single interface errors.)

**Since then (2026-12-25):** three repairs, each marked "Repair (Claude,
2026-12-25)" in the code and none changing a test's assertion. Brick 6 now
wraps the sensing where Brick 3 puts it, on the `HyphalAgent` inside each
`StructuralMemory` (31 of the 36 `sense_gradient` failures now pass), and the
test builders in Bricks 5 and 11 give the colony a copy of the test's list of
agents (the two `IndexError`s). **410 of the 480 tests now pass, and 70
fail.** [`docs/WHAT_THE_FIRST_RUN_SHOWS.md`](docs/WHAT_THE_FIRST_RUN_SHOWS.md)
says what changed and what the 7 failures left in Bricks 3 to 9 show.

[`known-failures.txt`](known-failures.txt) lists every failing test. CI checks
that a run fails exactly those tests. A new failure fails the check, and so does
a repaired test still on the list. So the list is always current, and each
repair shows in review.

## Run

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python3 tools/check_known_failures.py     # the check CI runs
python3 -m pytest bricks/brick1_hyphal_agent.py -q   # one Brick
```

Each Brick also runs as a script (`python3 bricks/brick7_assembly_baseline.py`)
and draws its figures with matplotlib.

## Where this came from

- **The full record:** the conversation and every piece of code in it,
  DeepSeek's drafts included, are in the private Open-Inquiry repository under
  `records/2026-12-20-conversation-code/`.
- **What was taken:** for each Brick, the last complete version DeepSeek wrote
  in a reply. Bricks 2 to 6 also appear later as interface summaries in the
  documentation; those are not code.
- **What was left out:** DeepSeek's one-line `smoke_test.py`, whose list of
  modules was never filled in.

## Licence

CC0 1.0 Universal ([LICENSE](LICENSE)), chosen by Jason on 2026-12-20 to match
the other project repositories.

Working on this repository: [AGENTS.md](AGENTS.md) and [STATUS.md](STATUS.md).
