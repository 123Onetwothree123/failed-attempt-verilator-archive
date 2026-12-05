# P7 status

Branch `p7`, worktree `/home/abc/gsim-sv-proto-p7`, base master `b033698`.
Program and measurements: `P7-PROGRAM.md`.

## Done

- Base model regenerated from the frozen EIR/groups: source sha
  `fe2bcd7c...` and binary sha `e580c14c...`, byte-identical to the Stage 4
  gate candidate. 200k prefix sha `1d40202d...`; full UART sha `0a299bbf...`,
  1,510,403 cycles, good trap.
- `--pass-profile` instrumentation (measurement-only; default codegen is
  byte-identical). 200k prefix: 2.000 settles/step, pre-edge settle is empty
  (0.019 non-empty words, 0.022 groups/step) while post-edge settle carries
  23.0 non-empty words, 94.4 groups and 22.6k ops/step. `dup/step = 0.019`
  (image-load only); no group executes twice per steady-state step.
- P7-C conclusion: there is no fixed-point pass loop; the second (pre) pass
  is a pure scan (100 words, 25 chunk calls) and does no work in steady state.
- **P7-C kept**: `--lazy-pre` 5.0555 -> 4.9570 s, **1.0172x**, every
  confirmation round 1.0135-1.0219, 200k/full UART bit-identical, `.text`
  +183 B.
- **P7-E kept (major)**: `--commit-changed` moves the reg-change compare to
  the producer and turns the dirty list into a candidate list. Isolated on
  top of lazy-pre: 4.9064 -> 4.1779 s, **1.1732x** (4 rounds,
  1.167-1.177). Cumulative g192 -> lazy-pre+commit-changed: 5.0417 ->
  4.1616 s, **1.2122x** (5 rounds, 1.197-1.218), full UART golden, `.text`
  -2.39%. Plain `-O3` = 4.162 s = **3.028x Verilator**. Gate passed.
- g192 census from `--pass-profile`: 2.000 settles/step, pre 0.019 live
  words/0.023 groups, post 31.4 live words/247.6 bit checks/123.1 groups/
  19.3k ops per step, 0 active words left at step end; commit 582.8 reg
  evals, 24.1 changes (4.13%); top 5/10/20% of groups = 25/42/60% of
  executions; live words are spread (31 of 100, 95% of 8-word clusters live).

- P7-A/B/D/E-chunk/F are measured no-gos; see `P7-REPORT.md`. P7-D switch
  and goto dispatch lose 36% / 6.3% on the prefix; chunk sizes other than
  the default 4 words/function are neutral or worse; the activity-heat group
  reorder is +2.7% on the prefix but 1.0003x on the full image (no-go).

## Final

`P7-REPORT.md` has the full report. Cumulative plain `-O3`:
**5.0417 -> 4.1616 s = 1.2122x** (5 rounds), second image **1.2190x**,
200k/full/fixtures bit-identical. 4.162 s = 3.028x Verilator.

## Rules in force

- `-j2` builds under `/home/abc/gsim-probe/build.lock`; timed runs under
  `/home/abc/gsim-probe/bench.lock` + `taskset -c 11`; discard
  `wall/user >= 1.15`; stop below 6 GB free.
- Independent A/B per item; correctness bit-identical; >= 1% item gate;
  >= 3% cumulative (<= 5.09 s, >= 2.47x).
