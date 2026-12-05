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
  is a pure scan and its structural bound is its 1.78% phase share.
  Candidate `--lazy-pre` generated and building.

## Next

- Full A/B of `--lazy-pre`.
- P7-A worklist prefix prototype; P7-B summary bitmap; P7-D dispatch forms.
- P7-E/F only if the data says the post-edge dispatch/body path can move.

## Rules in force

- `-j2` builds under `/home/abc/gsim-probe/build.lock`; timed runs under
  `/home/abc/gsim-probe/bench.lock` + `taskset -c 11`; discard
  `wall/user >= 1.15`; stop below 6 GB free.
- Independent A/B per item; correctness bit-identical; >= 1% item gate;
  >= 3% cumulative (<= 5.09 s, >= 2.47x).
