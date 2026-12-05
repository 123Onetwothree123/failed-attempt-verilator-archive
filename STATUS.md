# M2 status: parallel EIR codegen

Branch `m2-mt`, worktree `/home/abc/gsim-sv-proto-m2`. Base merged from
`origin/master` `fd66455` (P6) and `m1-design` (g192 K=64 owner maps). This
status reports the M2a milestone and the stop-rule verdict.

## Baseline change

The T=1 reference is now Stage 4b/P6: g192 groups, `--activation maskor`,
clang 23 `-O3`, T=1 4.583 s (M1 same-day median 4.612 s). GCC 5.06 s is kept
only as a cross-check. T=1 generated source is byte-identical to the frozen
g192/maskor source:

```
model.cpp sha256 3fb68096a45b45fe087ef2925be3d3e8607437e5fda6b0c6315d7b113c82a113
model.h   sha256 c8fdbd920672f1249c8566d3ca5e41e3df53f6f766520ec09db89b5d31d0e1a3
```

`cmp` passes for `--threads 1` against the origin/master generator output.
The T=1 header has no `<thread>`/`<atomic>`, no destructor, and the original
`settle_cN()`/`settle()`/`commit()`/`step()` layout.

## Implemented

- `gen/eir/codegen.py`: `--threads N` (default 1), `--partition auto|FILE`,
  `--mt-absorb defer|poll`. Default output is unchanged for N=1.
- Generic owner map: `owner[g]` array, per-slice group/owned-word lists,
  `myact_[T][128]` (plain, owner-only bits), `out_[T][T][16]` local cross
  masks, `inbox_[T][T][16]` `std::atomic<uint64_t>` (release `fetch_or`,
  acquire `exchange`, relaxed pre-check).
- Cross-slice field split: `std::atomic<T>` relaxed load/store for fields whose
  writer and any reader are in different slices; same-slice fields stay plain.
  Class-1 uses `std::atomic<gs_u128>`; the 1017-bit field uses
  `std::atomic<GsimWideT<16>>` (libatomic, not lock-free). Diagnostics with
  non-class-0 atomics removed did not change T=2 wall (1.523 s vs 1.523 s), so
  they are not the measured bottleneck. This is a correctness assumption for
  the wide field only; it was not exercised by a wide-only workload.
- maskor preserved: value store is branchless; same-slice activation is
  `f |= mask & (0-_t)` / `myact_[w] |= mask & (0-_t)`; cross-slice targets are
  accumulated in `out_[q][owner][word]` under `if (_t)` and flushed once per
  chunk (poll) or pass (defer) with a release `fetch_or`. This batches multiple
  fields in one group/target word into one atomic.
- Word scan: each slice iterates only its owned activity words in ascending
  order; only owned bits are examined. `myact_` is 128 B padded.
- Thread pool: T-1 workers plus the main slice-0 thread, sense-reversing padded
  barrier with per-thread OR slots and `pause`/`sched_yield(1024)`, step and
  commit generations, optional `GSIM_MT_PIN`. `inputs_dirty_` elides the empty
  pre settle; worker commit wait is a spin on `commit_gen_`.
- `bench/mt/build_mt.py`: one command builds T=1/2/4/8 with clang and gcc,
  under `build.lock`, with `-latomic`, emits `out/mt/build_mt.json` (sha,
  `.text`, compile wall/user/sys). Default absorb is `poll`.
- `bench/mt/partitions.json`: M1 g192 K=64 owner maps (795 entries); T=4 owner
  sha `ddfdb34a...`. The generator reads the owner arrays directly, not a
  re-derived K rule.

## Correctness

| build | prefix 200k | full 1,510,403 | cycles / trap |
|---|---|---|---|
| T=1 clang | golden `1d4020...` | golden `0a299b...` | 1,510,403 good |
| T=2 poll clang | golden | golden `0a299b...` | 1,510,403 good |
| T=2 defer clang | golden | golden `0a299b...` | 1,510,403 good |
| T=2 poll gcc | golden | golden `0a299b...` | 1,510,403 good |

UART full sha256 `0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e`,
prefix sha256 `1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274`.

## Timing (full image, one benchmark at a time, bench.lock)

T=2 uses `taskset -c 3,4`; T=1 uses `taskset -c 3`. Values are wall seconds.

| build | runs | median | user/wall | speedup vs T=1 clang |
|---|---|---:|---:|---:|
| T=1 clang | 4.655 / 4.639 / 4.635 | **4.639** | 1.00 | 1.00x |
| T=1 gcc | 5.113 | 5.113 | 0.99 | 0.91x |
| T=2 poll clang | 11.025 / 11.040 / 10.900 | **11.025** | 1.97 | **0.42x** |
| T=2 defer clang | 11.644 | 11.644 | 1.98 | 0.40x |
| T=2 poll gcc | 11.343 / 11.309 / 11.328 | **11.328** | 1.97 | 0.41x |

RSS ~136 MB for every build. `.text`: T=1 clang 1,094,789 B, T=2 poll clang
1,380,352 B, T=2 defer clang 1,360,704 B; T=1 gcc 1,513,386 B, T=2 poll gcc
1,628,199 B.

Prefix 200k: T=1 clang 0.716 s; T=2 poll 1.523 s; T=2 defer 2.179 s. The
per-cycle ratio matches the full image.

## Why T=2 is slower: measured decomposition

Instrumented poll prefix (200,000 program cycles + init, 203,827 `step()`):

| counter | total | per cycle |
|---|---:|---:|
| barrier passes (both threads) | 415,272 | 2.04 |
| inbox `exchange` (nonzero) | 3,009,997 | 14.8 |
| `fetch_or` after batching | 4,506,562 | 22.1 |
| group evaluations | 29,164,674 | 143.1 |
| nonzero activity words touched | 10,734,682 | 52.7 |

T=1 prefix group evaluations are 25,092,991 (123.1/cycle), so T=2 evaluates
only 1.16x more groups. The extra cost is not pass or evaluation explosion; it
is shared-state traffic. The cross-field count for T=2 K=64 is 2,810
(2,784 class-0, 24 class-1, one 3-lane, one 1017-bit), 17,851 field/reader
pairs.

Diagnostic owner maps (poll, same code, 200k prefix):

| partition | cross fields | cross pairs | wall s |
|---|---:|---:|---:|
| T=1 reference | 0 | 0 | 0.716 |
| 2 slices, one group in slice 1 (skew) | 26 | 51 | 0.777 |
| 2 contiguous halves | 2,172 | 16,379 | 1.301 |
| M1 K=64 (block-cyclic) | 2,810 | 17,851 | 1.523 |

Thread/barrier/commit overhead alone is ~8% (skew 0.777 vs 0.716). Moving to a
real 2-way partition adds 0.52-0.75 s of prefix cost from cross fields and
cross activations. The dominant term is the cross-slice field/cache-line
traffic that M1 explicitly left out of the wall model (risk #1); the atomic
width classes are not the cause. `perf` is not installed, so
`cache-misses,LLC-load-misses` could not be measured; the partition A/B above
is the substitute evidence.

## Stop-rule verdict

T=2 is 0.42x against T=1 clang (11.025 s vs 4.639 s), far below the 1.05x
stop threshold. Per the milestone rule, M2 stops here: no T=4/T=8 timing, no
parallel commit, no TSan, no further cache-layout work. Option B on this host
is synchronization/cache-traffic-bound at every split; the 8% fixed MT overhead
is not the problem, the 2,000+ cross fields are.

Barrier reference from M1 on `3,4,5,8`: T=4 spin+yield 215 ns (this is the
number the T=4 budget needed; it was not used because the run stopped at T=2).

## Reproduction

```sh
# T=1 byte identity
python3 -m gen.eir.codegen --eir out/eir/npc.eir.json \
  --groups out/eir/npc.groups.g192.json --cap 192 --activation maskor \
  --dirty-regs --threads 1 --out /tmp/t1
sha256sum /tmp/t1/model.cpp   # 3fb68096...

# T=2 full, clang, poll
python3 -m gen.eir.codegen --eir out/eir/npc.eir.json \
  --groups out/eir/npc.groups.g192.json --cap 192 --activation maskor \
  --dirty-regs --threads 2 --mt-absorb poll \
  --partition auto --out /tmp/t2
clang++ -O3 -std=c++17 -pthread -latomic -I /tmp/t2 /tmp/t2/model.cpp \
  bench/npc_main.cpp -o /tmp/npc_t2_clang
flock /home/abc/gsim-probe/bench.lock -c \
  "taskset -c 3,4 /home/abc/.local/bin/time -f '%e %U' /tmp/npc_t2_clang \
   /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin \
   --uart-out /tmp/t2.uart"
sha256sum /tmp/t2.uart   # 0a299bbf...

# All T and both compilers
python3 bench/mt/build_mt.py --threads 1 2 4 8
```

Binaries used for the table:
`/tmp/m2_npc_t1_g192_clang`, `/tmp/m2_npc_t2_poll_clang`,
`/tmp/m2_npc_t2_def_clang`, `/tmp/m2_npc_t1_g192`, `/tmp/m2_npc_t2_poll`.

## Unfinished / handoff

- Parallel commit, `cseed_`, TSan, T=4/T=8 timing, and the wide-field owner
  fix are not implemented because the T=2 stop rule fired. The code paths for
  T=4/T=8 exist and compile, but are unvalidated.
- `perf` is unavailable on this host; no hardware cache-counter evidence.
- The 1017-bit cross field uses a non-lock-free `std::atomic`; the diagnostic
  says that is not the T=2 bottleneck, but any future design should colocate it
  or use lane-wise atomics as M1 proposed.
