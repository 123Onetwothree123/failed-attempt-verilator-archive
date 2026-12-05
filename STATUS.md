# E2 status: EIR codegen

Updated: 2026-12-05. Branch `e2-codegen`, worktree
`/home/abc/gsim-sv-proto-s2e2`.

## State

- Frozen contract copied: `docs/EIR.md`, `docs/STAGE2-PROGRAM.md`.
- `gen/eir/codegen.py` emits a self-contained `model.h`/`model.cpp` with the
  Stage 1 `GsimModel` ABI and `gsim_port_*` helpers.
- Settle is a small number of large range functions (`settle_cN`) with every
  group body inline (GSIM `subStep` style). `--settle-chunk N` selects words per
  function (default 8; earlier measurements used 64).
- 8-bit coarse active words, initialized per-word with the exact valid bit
  mask.
- Per-value width classes: `uint64_t` (<=64), `unsigned __int128` (<=128),
  `GsimWideT<lanes>` (>128, lanes = ceil(width/64)).
- Nodes evaluated in id order, sinks in array order inside each group; field
  updates compare and activate direct-consumer groups; same-group nodes are
  locals; single-use same-group comb nodes are inlined.
- Registers write persistent next buffers. Commit-all is the reference path.
  A compact per-class dirty list (`--dirty-regs`) exists but is a measured
  loss here; do not use it.
- Local CSE inside a group (`--cse-max-ops`, default 8) is implemented but a
  measured loss on this design; use `--cse-max-ops 0` to disable.
- Profile counters: primitive tree ops in evaluated expressions (op nodes
  only, matching the EIR contract), plus groups checked/active.

## Correctness

- Fixture `tests/eir_codegen/fixtures/min.eir.json` (inputs, reg, comb
  add/mux, mem_read, mem_write, fwrite) compiles and matches an independent
  EIR reference on 40 cycles for cap 1/2/3/4/8, `--no-inline`, CSE on/off and
  dirty on/off.
- **200k UART prefix: PASS** (80 bytes, nonzero, exact prefix of the golden
  UART) for fallback groups and E3 g64/g128/g192/g256/g320/g384.
- **Full NPC: PASS** on g64 (8.950 s) and g320 (7.231 s), taskset -c 2:
  UART 513 B sha `0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e`,
  checksum `201d82f4a3363350`, halt pc `0x80003aa6`, good trap, cycles
  `1,510,403`.

## Measurements (prefix 200k, taskset -c 2)

| variant | groups | prefix wall | notes |
|---|---:|---:|---|
| fallback cap35 | 267 | 1.185 s | initial |
| E3 g40 | 4333 | 1.424 s | smaller groups lose |
| E3 g64 | 2498 | 1.186 s | full 8.950 s |
| E3 g128 | 1217 | 1.103 s | |
| E3 g192 | 795 | 1.032 s | |
| E3 g256 | 615 | 1.046 s | |
| E3 g320 | 518 | 0.989 s | full 7.231 s, best |
| E3 g384 | 448 | not measured | compiled |
| b2f2 + g40 | 3142 | 1.664 s | low-F loses |
| b2f2 + g256 | 539 | 1.431 s | low-F loses |
| none + g256 | 589 | 1.568 s | low-F loses |
| g192 + old switch dirty | - | 1.63 s | discard |
| g256 + CSE 8/16/all | 615 | 1.12 s | 12.9k ops saved, still slower |

g320 full profile: groups_checked 194.7/cyc, groups_active 103.7/cyc,
ops 25,081/cyc with the old leaf-inclusive counter (op-only counter now
emits a lower value). `.text` 1,234,835 B; model.cpp 46,375 lines (8.0 MB);
compile 106 s; `.text` on the 8-word-chunk build 1,203,075 B, compile 59 s.

## Next

1. Finish chunk 4/2 prefix A/B; pick the best settle function split.
2. Run E1's `out/eir/fixtures/*.eir.json` through the fixture harness.
3. Full-run the best merge candidate (g320, best chunk, CSE off).
4. Record idle/3-round wall and finalize the candidate.
