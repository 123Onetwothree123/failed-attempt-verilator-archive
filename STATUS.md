# M3 status: MT correctness and fair A/B

Branch `m3-bench`, worktree `/home/abc/gsim-sv-proto-m3`.  Base was `2b54e60`
(an early M1 snapshot); this branch now merges `origin/master` (`7970ffd`,
Stage 4b maskor + g192), `origin/mt-lead` (`MT-PROGRAM.md`) and `m1-design`
through `0ef63ab` (g192 measurements, corrected Verilator baseline, T=4
barrier, cross-slice edge cost).
The only merge conflict was `gen/eir/codegen.py`: resolved by keeping both the
Stage 4b `--activation maskor` default and M1's `--profile-mt` measurement
option.  Regenerating the default model reproduces the Stage 4b artifact
byte-for-byte (below), so the resolution is behaviour-neutral.

The Verilator binaries under `out/mt/verilator/` are copies of M1's corrected
builds (sha256 matches `bench/results/mt/verilator/t*.build.meta`):
T=2 `dcd5fc90` (`--threads 2`), T=4 `139869b7` (`--threads 4`, 45 mtasks),
T=8 `de59e5e7` (`--threads 8`, 93 mtasks).  T=1 is the original single-thread
binary `387dc87b`.

## Delivered

| item | path | state |
|---|---|---|
| frozen T=1 reference build | `bench/mt/build_t1.sh` | complete, reproducible |
| shared lock/core/timing/golden helpers | `bench/mt/common.py` | complete |
| 200k prefix + full golden checker with bisection | `bench/mt/check_mt.py` | complete |
| fair interleaved A/B, JSON + report | `bench/mt/ab_mt.py` | complete |
| self-check raw runs | `bench/results/mt/{check-self-full,ab-self-prefix,ab-self-t1}` | committed |
| T=1 build meta | `bench/results/mt/t1.build.meta` | committed |
| tool documentation | `bench/mt/README.md` | updated |

## T=1 reference (final Gate baseline)

`bench/mt/build_t1.sh` runs codegen with
`--groups out/eir/npc.groups.g192.json --cap 192 --activation maskor
--dirty-regs`, then `g++ -O3 -std=c++17` with `bench/npc_main.cpp`.

| item | value |
|---|---|
| EIR | `out/eir/npc.eir.json` sha `6da3283d...` |
| groups | `out/eir/npc.groups.g192.json` sha `2b112c92...` |
| groups / fields / C / active words | 795 / 5,201 / 40,014 / 100 |
| `model.cpp` | sha `3fb68096...` (8,971,538 B), identical to Stage 4b `default-model` |
| `model.h` | sha `c8fdbd92...` (4,782 B), identical to Stage 4b `default-model` |
| binary | `out/mt/npc_t1` sha `55cdbb1b...` (the published 5.024 s gate build) |
| `.text` | 1,457,185 B |

Golden is unchanged.  g192 + maskor produces byte-identical UART: 200k prefix
80 B sha `1d40202d...`; full 513 B sha `0a299bbf...`, checksum
`201d82f4a3363350`, 1,510,403 cycles, PC `0x80003aa6`, code 0, good trap.
So the g320/Stage 2 golden is also the g192/maskor golden.

## Self-check (2026-12-06, cores 3, `bench.lock`, one simulator at a time)

All runs used `flock /home/abc/gsim-probe/bench.lock -c 'taskset -c ...'`.
The bench lock was held by other MT work during part of the window: recorded
lock waits were 16.4-16.9 s (prefix/T=1 A/B) and 30.6-42.6 s (full check).
Wall time is measured from a timestamp written *after* the lock is acquired,
so those waits do not contaminate the numbers; the wait is reported separately.

| check | point | wall s (min/median/max) | user s | RSS KiB | golden |
|---|---|---|---:|---:|---|
| `check_mt.py` 200k prefix | T=1 | 0.724 | 0.663 | 136,376 | PASS |
| `check_mt.py` full | T=1 | 5.022 | 4.965 | 136,512 | PASS |
| `ab_mt.py`, 2 rounds, prefix | prototype T=1 | 0.723/0.726/0.729 (0.80% spread) | 0.659 | 136,388 | PASS |
| `ab_mt.py`, 2 rounds, full | prototype T=1 | 5.023/**5.026**/5.029 (0.11%) | 4.967 | 136,512 | PASS |
| `ab_mt.py`, 2 rounds, full | Verilator T=1 | 12.738/**12.769**/12.801 (0.50%) | 12.703 | 139,264 | PASS |

- T=1 prototype is **5.026 s**, i.e. **1.000x** the published 5.024 s
  (within 0.04%); the earlier `check_mt` run saw 5.022 s.
- Verilator T=1 is 12.769 s here vs M1's 12.60-12.70 s; 2.541x relative to
  the prototype.  This is the same order and the same host state as M1.
- `wall/user` 1.012 (prototype) and 1.005 (Verilator), both under the 1.15
  acceptance limit; `user/wall` 0.99, as expected for one thread.
- RSS 136.5 MB (prototype) and 139.3 MB (Verilator), from `wait4 ru_maxrss`.
- The 2.6% difference between the 5.026 A/B median and 5.022 single check is
  host noise; both are within 1% of 5.024.

Self-check conclusions: bench lock, per-T core sets, `taskset`, post-lock
timing, RSS, golden comparison, variance retry and report generation all
work.  The failure paths were exercised too: forcing a `cycles` mismatch made
`check_mt.py` stop on `full.cycles` with exit 2 and `ab_mt.py` stop on the
first point with exit 2, and the bisection loop was unit-tested on synthetic
UART data (first divergent cycle found at 510 of 10,000).  Verilator build verification accepts exactly T=1/2/4/8 (declared
`--threads` and meta sha match the binaries) and would refuse a mismatched
build.

**One accident, not used:** a first A/B invocation used the default point set
and therefore also ran Verilator T=2/4/8 once.  Those artifacts were deleted
and no number from them is used.  T=8 was visibly contended (147% spread,
26.6 s median) because cores 9-12 were shared, which is exactly why T=4/T=8
timings stay deferred to the final isolated window.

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
| 1 | `out/mt/npc_t1` (frozen) and the M2 same-generator T=1 build | `out/mt/model_t1` | `3` |
| 2 | `out/mt/npc_t2` | `out/mt/model_t2` | `3,4` |
| 4 | `out/mt/npc_t4` | `out/mt/model_t4` | `3,4,5,8` |
| 8 | `out/mt/npc_t8` | `out/mt/model_t8` | `3,4,5,8,9,10,11,12` |

M2 may keep its artifacts in `/home/abc/gsim-sv-proto-m2/out/mt/`; M3 will
pass the real paths with `--proto T=PATH --proto-model T=DIR`, so the names
above are a convention, not a hard requirement.  The prototype CLI must stay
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
   (threads, partition/owner map, block-cyclic K, dirty-reg changes).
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
5. Full A/B (3 rounds, interleaved, one point at a time): frozen T=1, M2 T=1,
   prototype T=2, Verilator T=1 and T=2.  T=4/T=8 only in the final isolated
   window when cores `3,4,5,8` (and `9-12` for T=8) are confirmed idle.
6. Final gate table: prototype T=1 (published 5.024 s), prototype T=4 (M2),
   Verilator T=4 (7.01 s), GSIM (2.870 s); report T=4 speedup vs 5.024 and the
   ratio vs Verilator T=4, plus T=2 scaling and the same-thread table.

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
