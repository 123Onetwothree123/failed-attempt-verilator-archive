# M3 status: MT correctness and fair A/B

Branch `m3-bench`, worktree `/home/abc/gsim-sv-proto-m3`.  Base was `2b54e60`
(an early M1 snapshot); this branch now merges `origin/master` through
`ed41747` (P7 `--lazy-pre` + `--commit-changed`) and `defbe40` (P6 compiler
cross-validation), `origin/mt-lead` (`MT-PROGRAM.md`) and `m1-design` through
`0ef63ab` (g192 measurements, corrected Verilator baseline, T=4 barrier,
cross-slice edge cost).  The only code conflicts were in
`gen/eir/codegen.py`: resolved by keeping both M1's `--profile-mt`
measurement option and P7's new flags; with the P7 flags the merged generator
reproduces `out/p7/g192/def` byte-for-byte (`da14bec0...`), so the resolution
is behaviour-neutral.  The P6/P7 merges otherwise conflicted only in this
status file.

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
| self-check raw runs | `bench/results/mt/{check-self-p7,ab-self-p7-prefix,ab-self-p7-full}` | committed |
| T=1 build meta | `bench/results/mt/{t1,t1_gcc}.build.meta` | committed (clang / gcc) |
| tool documentation | `bench/mt/README.md` | updated |

## T=1 reference (final Gate baseline)

`bench/mt/build_t1.sh` runs codegen with
`--groups out/eir/npc.groups.g192.json --cap 192 --activation maskor
--dirty-regs --lazy-pre --commit-changed` (P7), then `-O3 -std=c++17` with
`bench/npc_main.cpp`.  The compiler is selected with `CXX`: `clang++` is the
default and writes `out/mt/npc_t1` / `bench/results/mt/t1.build.meta`; `g++`
writes `out/mt/npc_t1_gcc` / `t1_gcc.build.meta`.  `T1_SKIP_CODEGEN=1` reuses
the model, and the script fails unless `model.cpp` is still sha
`da14bec0...`.

| item | value |
|---|---|
| EIR | `out/eir/npc.eir.json` sha `6da3283d...` |
| groups | `out/eir/npc.groups.g192.json` sha `2b112c92...` |
| groups / fields / C / active words | 795 / 5,201 / 40,014 / 100 |
| `model.cpp` (P7) | sha `da14bec0626b...` (8,978,182 B), byte-identical to P7 `def` |
| `model.h` (P7) | sha `79ff965a...`, byte-identical to P7 `def` |
| clang 23.1.5 `-O3` (Gate) | `out/mt/npc_t1` sha `b5bf25fd...`, `.text` 1,017,687 B |
| GCC 16.2.1 `-O3` (cross-check) | `out/mt/npc_t1_gcc` sha `265515d6...`, `.text` 1,421,000 B |
| published clang T=1 | **3.9015 s** (P6 cross-validation, Gate) |
| published GCC T=1 | 4.1788 s (P6 cross-validation) |
| published GCC PGO T=1 | **2.9758 s** (P6, workload-specific: 200k same-image training) |
| GSIM / Verilator T=4 references | 2.870 s / 7.01 s |

The clang binary's `.text` (1,017,687 B) and RSS (136,084 KiB) match the P6
cross-validation exactly; the GCC `.text` (1,421,000 B) also matches.  PGO is
a release alternative only: its profile is trained on the first 200,000 cycles
of the same image, so every PGO number must be labelled workload-specific and
is never the plain Gate baseline.

Golden is unchanged.  g192 + maskor + P7 produces byte-identical UART: 200k
prefix 80 B sha `1d40202d...`; full 513 B sha `0a299bbf...`, checksum
`201d82f4a3363350`, 1,510,403 cycles, PC `0x80003aa6`, code 0, good trap.

## Self-check: clang + P7 T=1 (2026-12-06, cores 3)

Every timing window was wrapped **outside** in
`flock /home/abc/gsim-probe/build.lock` (no other build can start), and each
run inside that is wrapped in `flock bench.lock -c 'taskset -c 3 ...'`.  This
is the build-lock-then-bench-lock order the other MT workers also use.  Wall
is measured from a timestamp written after the bench lock is acquired.

| check | point | wall s (min/median/max) | user s | RSS KiB | golden |
|---|---|---|---:|---:|---|
| `check_mt.py` 200k prefix | clang T=1 | 0.563 | 0.503 | 136,020 | PASS |
| `check_mt.py` full | clang T=1 | 3.902 | 3.840 | 135,848 | PASS |
| `ab_mt.py`, 3 rounds, prefix | clang T=1 | 0.562/0.562/0.571 (1.70%) | 0.503 | 135,928 | PASS |
| `ab_mt.py`, 3 rounds, full | clang T=1 | 3.909/**3.910**/3.928 (0.49%) | 3.854 | 135,956 | PASS |
| `ab_mt.py`, 3 rounds, full | gcc T=1 (cross) | 4.114/**4.151**/4.155 (1.01%) | 4.085 | 136,352 | PASS |
| `ab_mt.py`, 3 rounds, full | Verilator T=1 | 12.660/**12.701**/12.701 (0.32%) | 12.627 | 139,200 | PASS |

- clang + P7 T=1 is **3.902-3.910 s** wall, **user 3.840-3.854 s**: +0.02% to
  +0.22% against the published 3.9015 s, and inside the expected 3.83-3.90 s
  user range.  This is the new Gate baseline.
- gcc cross-check is 4.151 s (published 4.1788 s); clang/gcc ratio 1.062x.
- Verilator T=1 is 12.701 s; clang is 3.25x faster.
- `wall/user` 1.016 (clang), 1.013 (gcc), 1.004 (Verilator), all under 1.15.
- P7 flags were verified from the build meta for every prototype point
  (`--lazy-pre`, `--commit-changed`); without them `ab_mt.py` refuses (exit 3).
- The earlier GCC-only self-check (5.026 s) and clang non-P7 self-check
  (4.598/4.633 s) remain in `bench/results/mt/` as history.

## Final Gate table (to fill when M2 publishes T=4)

Gate is **clang plain + P7**: T=4 must be <= 3.9015/1.8 = **2.167 s**.
The release table adds GCC PGO + MT (absolute wall and ratios), always marked
workload-specific.  Every ratio is a speedup (`base / this build`).

| build | compiler | T | wall s | speedup vs clang T=1 | speedup vs Verilator T=4 | speedup vs GSIM |
|---|---|---:|---:|---:|---:|---:|
| frozen T=1 (Gate) | clang 23 `-O3` | 1 | **3.9015** | 1.000x | 1.797x | 0.736x |
| frozen T=1 (measured) | clang 23 `-O3` | 1 | 3.910 | 1.000x | 1.793x | 0.734x |
| frozen T=1 cross-check | GCC 16 `-O3` | 1 | 4.151-4.179 | 0.934-0.940x | 1.677-1.689x | 0.687-0.691x |
| frozen T=1 release alt | GCC 16 PGO | 1 | 2.9758 | 1.311x | 2.356x | 0.964x |
| **M2 T=4 (Gate)** | **clang plain** | 4 | _pending, <= 2.167_ | _pending_ | _pending_ | _pending_ |
| M2 T=4 cross-check | gcc plain | 4 | _pending_ | _pending_ | _pending_ | _pending_ |
| M2 T=4 release alt | GCC PGO | 4 | _pending_ | _pending_ | _pending_ | _pending_ |
| **M2 T=8 (G1 only)** | **clang** | 8 | _pending, single run_ | _single run_ | _single run_ | _single run_ |
| Verilator | Verilator | 4 | 7.01 | 0.557x | 1.000x | 0.409x |
| GSIM | GSIM | 1 | 2.870 | 1.360x | 2.443x | 1.000x |

If M2 supplies only a T=4 PGO binary and no same-generator T=1 PGO, the PGO
row uses the published 2.9758 s from P6's same-day cross-validation and the
report says so explicitly.

**G1 T=8:** bit-identical correctness at T=8 is required, but it is a
**single-run** check: one 200k prefix and one full image on the eight
dedicated cores `3,4,5,8,9,10,11,12` under `bench.lock`, never fewer than eight
cores.  The T=8 row reports that one wall/cycles/correctness measurement and
is explicitly **not** a 3-round timing point (`check_mt.py`, not `ab_mt.py`).
Until M2 publishes a T=8 binary, **G1 T=8 is NOT covered**; it is not inferred
from T=2/T=4 and must not be reported as passing.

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
   drift (target: within 1% of 3.9015 s).
4. Write the result into `STATUS.md`, commit and notify the lead.  Do not
   start the full A/B until the lead schedules the window.
5. Full A/B (3 rounds, interleaved, one point at a time):
   `clang:1=out/mt/npc_t1`, `gcc:1=out/mt/npc_t1_gcc`, M2 T=2/T=4 in both
   compilers, and Verilator T=1/2/4.  T=4 uses `3,4,5,8` and only runs in the
   final isolated window.
   T=8 is **G1 only**: `check_mt.py --bin 8=PATH` once for prefix and once for
   full on `3,4,5,8,9,10,11,12`; do not run a multi-round T=8 A/B.  If M2 has
   no T=8 binary, record G1 T=8 as uncovered.
6. Final gate table: clang T=1 (3.9015 s published), clang T=4 (M2, Gate
   <= 2.167 s), gcc T=4, GCC PGO T=4 (release, workload-specific), Verilator
   T=4 (7.01 s), GSIM (2.870 s), and the T=8 G1 single run.  Report T=4
   speedup vs 3.9015 (and vs the measured clang T=1), the ratios vs Verilator
   T=4 and GSIM, and T=2 scaling.  Never compare a clang MT build against the
   gcc or PGO T=1 baseline.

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
