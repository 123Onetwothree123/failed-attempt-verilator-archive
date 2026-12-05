# M3 status: MT correctness and fair A/B

Branch `m3-bench`, worktree `/home/abc/gsim-sv-proto-m3`.  Base was `2b54e60`
(an early M1 snapshot); this branch now merges `origin/master` (`7970ffd`,
Stage 4b maskor + g192, then `fd66455` P6 clang baseline), `origin/mt-lead`
(`MT-PROGRAM.md`) and `m1-design` through `0ef63ab` (g192 measurements,
corrected Verilator baseline, T=4 barrier, cross-slice edge cost).
The only code conflict was `gen/eir/codegen.py`: resolved by keeping both the
Stage 4b `--activation maskor` default and M1's `--profile-mt` measurement
option.  The P6 merge only conflicted in this status file.  Regenerating the default model reproduces the Stage 4b artifact
byte-for-byte (below), so the resolution is behaviour-neutral.

The Verilator binaries under `out/mt/verilator/` are copies of M1's corrected
builds (sha256 matches `bench/results/mt/verilator/t*.build.meta`):
T=2 `dcd5fc90` (`--threads 2`), T=4 `139869b7` (`--threads 4`, 45 mtasks),
T=8 `de59e5e7` (`--threads 8`, 93 mtasks).  T=1 is the original single-thread
binary `387dc87b`.

## Delivered

| item | path | state |
|---|---|---|
| frozen T=1 reference build | `bench/mt/build_t1.sh` | clang (Gate) and gcc (cross-check), source-sha guarded |
| shared lock/core/timing/golden helpers | `bench/mt/common.py` | complete |
| 200k prefix + full golden checker with bisection | `bench/mt/check_mt.py` | complete |
| fair interleaved A/B, JSON + report | `bench/mt/ab_mt.py` | tagged points, compiler labels, per-compiler T=1 baselines |
| self-check raw runs | `bench/results/mt/{check-self-full,ab-self-prefix,ab-self-t1}` | committed |
| T=1 build meta | `bench/results/mt/t1.build.meta` | committed |
| tool documentation | `bench/mt/README.md` | updated |

## T=1 reference (final Gate baseline)

`bench/mt/build_t1.sh` runs codegen with
`--groups out/eir/npc.groups.g192.json --cap 192 --activation maskor
--dirty-regs`, then `-O3 -std=c++17` with `bench/npc_main.cpp`.  The compiler
is selected with `CXX`: `clang++` is the default and writes
`out/mt/npc_t1` / `bench/results/mt/t1.build.meta`; `g++` writes
`out/mt/npc_t1_gcc` / `t1_gcc.build.meta`.  `T1_SKIP_CODEGEN=1` reuses the
model, and the script fails unless `model.cpp` is still sha `3fb68096...`.

| item | value |
|---|---|
| EIR | `out/eir/npc.eir.json` sha `6da3283d...` |
| groups | `out/eir/npc.groups.g192.json` sha `2b112c92...` |
| groups / fields / C / active words | 795 / 5,201 / 40,014 / 100 |
| `model.cpp` | sha `3fb68096...` (8,971,538 B), identical to Stage 4b `default-model` |
| `model.h` | sha `c8fdbd92...` (4,782 B), identical to Stage 4b `default-model` |
| clang 23.1.5 `-O3` (Gate) | `out/mt/npc_t1` sha `dbec8021...`, `.text` 1,040,743 B |
| GCC 16.2.1 `-O3` (cross-check) | `out/mt/npc_t1_gcc` sha `55cdbb1b...`, `.text` 1,457,185 B |
| published clang T=1 | **4.583 s** (P6 gate) |
| published GCC T=1 | 5.063 s (P6); earlier M3 build measured 5.026 s |
| GSIM / Verilator T=4 references | 2.870 s / 7.01 s |

Both compilers build the same model source; only the binary and `.text` differ.
The clang binary's `.text` and RSS match the P6 report exactly (1,040,743 B,
136,108 KiB).

Golden is unchanged.  g192 + maskor produces byte-identical UART: 200k prefix
80 B sha `1d40202d...`; full 513 B sha `0a299bbf...`, checksum
`201d82f4a3363350`, 1,510,403 cycles, PC `0x80003aa6`, code 0, good trap.
So the g320/Stage 2 golden is also the g192/maskor golden.

## Self-check: clang T=1 (2026-12-06, cores 3, `bench.lock`)

All runs used `flock /home/abc/gsim-probe/bench.lock -c 'taskset -c ...'`.
Wall is measured from a timestamp written *after* the lock is acquired, so
lock waits are reported separately and do not contaminate the numbers.

| check | point | wall s (min/median/max) | user s | RSS KiB | golden |
|---|---|---|---:|---:|---|
| `check_mt.py` 200k prefix | clang T=1 | 0.664 | 0.594 | 135,980 | PASS |
| `check_mt.py` full | clang T=1 | 4.598 | 4.533 | 136,108 | PASS |
| `ab_mt.py`, 2 rounds, prefix | clang T=1 | 0.664/0.665/0.667 (0.57%) | 0.607 | 135,942 | PASS |
| `ab_mt.py`, 2 rounds, full | clang T=1 | 4.610/**4.633**/4.656 (1.00%) | 4.565 | 136,104 | PASS |
| `ab_mt.py`, 2 rounds, full | gcc T=1 (cross-check) | 5.075/**5.098**/5.122 (0.93%) | 5.035 | 136,456 | PASS |
| `ab_mt.py`, 2 rounds, full | Verilator T=1 | 12.844/**12.927**/13.011 (1.29%) | 12.829 | 139,268 | PASS |

- clang T=1 is **4.598-4.633 s** (single clean run 4.598 s, 2-round median
  4.633 s): **+0.3% to +1.1%** against the 4.583 s P6 gate and **+0.5%**
  against 4.612 s (the user's independent median).  Same order, well inside
  run-to-run noise.
- gcc T=1 is 5.098 s in the same interleaved run (P6 5.063, earlier M3 5.026);
  the clang/gcc ratio is 1.101x.
- Verilator T=1 is 12.93 s in this window (M1 12.60-12.70 s, M3 earlier 12.77 s);
  the host was busier, but the clang-vs-Verilator ratio is 2.79x and the
  Verilator point passed its own 1.29% variance screen.
- `wall/user` 1.015 (clang), 1.013 (gcc), 1.008 (Verilator), all under 1.15;
  `user/wall` 0.99 for all three.
- The earlier GCC-only self-check (5.026 s, `ab-self-t1` / `check-self-full`)
  is superseded by the P6 baseline but retained as history.

Self-check conclusions: bench lock, per-T core sets, `taskset`, post-lock
timing, RSS, golden comparison, compiler labelling, variance retry and report
generation all work.  The failure paths were exercised too: forcing a
`cycles` mismatch made `check_mt.py` stop on `full.cycles` with exit 2 and
`ab_mt.py` stop on the first point with exit 2, and the bisection loop was
unit-tested on synthetic UART data (first divergent cycle found at 510 of
10,000).  Verilator build verification accepts exactly T=1/2/4/8 (declared
`--threads` and meta sha match the binaries) and would refuse a mismatched
build.

**One accident, not used:** an earlier default A/B invocation ran Verilator
T=2/4/8 once; those artifacts were deleted and no number from them is used.
T=8 was visibly contended (147% spread) because cores 9-12 were shared, which
is why T=4/T=8 timings stay deferred to the final isolated window.

## Final Gate table (to fill when M2 publishes T=4)

The Gate rows are clang for T=1 and both compilers for the M2 T=4 build.
Every ratio is a **speedup**: `base wall / this build wall`, base = 4.583 s
(clang T=1), 7.01 s (Verilator T=4), 2.870 s (GSIM).  A value below 1 means
this build is slower than the base.

| build | compiler | T | wall s | speedup vs clang T=1 | speedup vs Verilator T=4 | speedup vs GSIM |
|---|---|---:|---:|---:|---:|---:|
| frozen T=1 (published Gate) | clang 23 `-O3` | 1 | **4.583** | 1.000x | 1.530x | 0.626x |
| frozen T=1 (M3 self-check) | clang 23 `-O3` | 1 | 4.60-4.63 | 1.000x | 1.530x | 0.626x |
| frozen T=1 (cross-check) | GCC 16 `-O3` | 1 | 5.06-5.10 | 0.899-0.906x | 1.375-1.385x | 0.563-0.567x |
| **M2 T=4** | **clang** | 4 | _pending_ | _pending_ | _pending_ | _pending_ |
| M2 T=4 | gcc | 4 | _pending_ | _pending_ | _pending_ | _pending_ |
| Verilator | Verilator | 4 | 7.01 | 0.654x | 1.000x | 0.409x |
| GSIM | GSIM | 1 | 2.870 | 0.626x | 2.443x | 1.000x |

At the previous 2.3 s T=4 target, clang T=4 would be **1.99x** vs clang T=1,
**3.05x** vs Verilator T=4 and **1.25x** vs GSIM (faster than both).

## Design status at the time of this self-check

M1's current numbers are `MT-DESIGN.md` section 0 (g192, maskor).  Two results
matter to M3's plan:

- T=4 barrier on dedicated cores 3,4,5,8 is **215.2 ns** (measured, not
  extrapolated); Verilator T=4 stays 7.01 s.
- M1's cross-slice edge microbench (`bench/mt/cross_edge_bench.cpp`) measured
  6.4-14.7 ns per cross-slice edge, which adds 1.7-3.9 s over the full image
  and invalidates the earlier 1.70x/1.98x block-cyclic prediction (corrected
  T=4: 1.08x serial / 1.18x with a 4-way commit in the best case, slower than
  T=1 in the four-thread steady state).  M2's direction after this correction
  belongs to the lead; M3's correctness and A/B interface below is unchanged.

## Interfaces for M2

Binary/model naming the harness expects:

| T | binary | model dir | cores |
|---:|---|---|---|
| 1 | `out/mt/npc_t1` (clang Gate), `out/mt/npc_t1_gcc` (cross-check), M2 same-generator T=1 builds | `out/mt/model_t1` | `3` |
| 2 | `out/mt/npc_t2` | `out/mt/model_t2` | `3,4` |
| 4 | `out/mt/npc_t4` | `out/mt/model_t4` | `3,4,5,8` |
| 8 | `out/mt/npc_t8` | `out/mt/model_t8` | `3,4,5,8,9,10,11,12` |

M2 may keep its artifacts in `/home/abc/gsim-sv-proto-m2/out/mt/`; M3 will
pass the real paths with `--proto TAG:T=PATH --proto-model TAG:T=DIR`, so the
names above are a convention, not a hard requirement.  Tags separate the
compilers, e.g. `--proto clang:4=/path/npc_t4_clang --proto gcc:4=/path/npc_t4_gcc`;
the compiler is read from the matching `*.build.meta` (or `--compiler TAG=CXX`)
and printed in the report.  The prototype CLI must stay
`<binary> <image> [max-cycles] --uart-out FILE` (the `npc_main.cpp` harness).
If threads are selected by environment instead of one binary per T, M2 must
state the variable: the harness supports `--proto-env T=K=V` and `--env K=V`
(e.g. `--proto-env 2=GSIM_THREADS=2`).

The A/B invokes, per point, exactly:

```sh
flock /home/abc/gsim-probe/bench.lock -c \
  'taskset -c <cores> <binary> <image> --uart-out <uart>'
```

Core sets are fixed per T (above) and can be overridden with
`--cores T=LIST`.  A point is marked **blocked** (no number reported) if a
target core is not idle within `--idle-timeout` (600 s).

What M3 needs in M2's `STATUS.md` before the first T=2 run:

1. Paths, source/binary shas, build flags, generator arguments for every T
   (threads, partition/owner map, block-cyclic K, dirty-reg changes), for
   **both clang and gcc** (same model source, `.text` and binary sha differ).
   M1 publishes the owner arrays in `bench/mt/partitions.json` and
   `bench/results/mt/owner_map_t{2,4,8}_k64.json`; M2 must pass the owner
   array, not a K number (M2's run length vs M1's run count differ).
2. Measured settle pass distribution per phase (1 / 2 / 3+ passes) on the
   200k prefix and, if available, the full image.
3. Barrier cost measured per T on the dedicated core set (not extrapolated),
   including the T=4 number on `3,4,5,8`.
4. TSan result on the 200k prefix, with compiler and flags.
5. `stats.json` partition keys: `threads`, slice/owner map, cross-slice field
   and activation counts, and whether the empty pre-settle is elided.
6. Thread selection mechanism and pinning environment (`GSIM_THREADS`,
   `GSIM_MT_PIN`, or one binary per T), plus any deviation from the M1 design.
7. A same-generator T=1 build so codegen regressions are separable from MT.

## Plan when M2's T=2 binary appears

1. Locate the binary/model from M2's `STATUS.md` (or
   `/home/abc/gsim-sv-proto-m2/out/mt/`), record shas.
2. `check_mt.py --bin 2=<path> --skip-full` first; on PASS run the full image.
   Any mismatch stops, bisects to the first divergent cycle with max-cycles,
   and records the first field plus expected/observed UART windows.
3. If M2 provides a T=1 build from the same generator, run the full golden
   check and a 2-round T=1 A/B against the frozen binary to rule out codegen
   drift (target: within 1% of 5.024 s).
4. Write the result into `STATUS.md`, commit and notify the lead.  Do not
   start the full A/B until the lead schedules the window.
5. Full A/B (3 rounds, interleaved, one point at a time):
   `clang:1=out/mt/npc_t1`, `gcc:1=out/mt/npc_t1_gcc`, M2 T=2/T=4 in both
   compilers, and Verilator T=1/2/4.  T=4 uses `3,4,5,8` and only runs in the
   final isolated window; T=8 stays deferred.
6. Final gate table: clang T=1 (4.583 s published), clang T=4 (M2), gcc T=4
   (M2), Verilator T=4 (7.01 s), GSIM (2.870 s); report T=4 speedup vs 4.583
   (and vs the measured clang T=1), the ratio vs Verilator T=4, and T=2
   scaling.  Never compare a clang MT build against the gcc T=1 baseline.

## Known limits / follow-ups

- The Verilator NPC has no cycle limit, so the 200k prefix A/B is
  prototype-only; Verilator correctness is checked on the full image.
- Signal-level mismatch localisation needs M2's per-cycle signal dump; the
  current bisection stops at the first divergent cycle and UART byte.  The
  hook is `check_mt.py` `phase_result`/`bisect`.
- Verilator model-source bytes are read from M1's `obj_dir` (read-only path,
  `--verilator-objdir-root`); prototype model bytes are from `out/mt/model_t1`.
- Variance retries re-measure the offending points as a new interleaved batch;
  a point that stays above 3% is reported with `variance above threshold` and
  does not silently enter the gate numbers.
