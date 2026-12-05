# MT final result: negative, keep the single-thread model

Date: 2026-12-06.  Owner: M3.  Branch `m3-bench`, worktree
`/home/abc/gsim-sv-proto-m3`.  Inputs: M2 `m2-mt` at `225e1f9` (best T=2
skew), P7 default model (`model.cpp` sha `da14bec0...`), M1 corrected
Verilator builds, P6 compiler cross-validation (`3.9015 / 4.1788 / 2.9758 s`).

**Conclusion: MT is slower than its own T=1.**  The best T=2 point is the
nearly-unsplit 794+1 skew map at **5.002 s** (M3 3-round median), i.e.
**0.780x** of clang P7 T=1 (3.9015 s); the K=64 atomic poll build is
**0.359x**, the bitmap build **0.335x**.  No point reaches 1.05x, let alone
the 1.15x publish threshold.  The cost is communication/synchronization-bound
(barrier + cross-slice field traffic), not partition imbalance.  **Do not
publish MT; keep the T=1 model.**

## Method

- Final A/B: 3 rounds, fixed interleaved order, one simulator at a time,
  clang T=1 and best T=2 skew only.  Every run was wrapped in
  `flock /home/abc/gsim-probe/bench.lock -c 'taskset -c ...'`; the whole
  window was wrapped in `flock /home/abc/gsim-probe/build.lock` so no other
  build could start.  T=1 uses core 3, T=2 uses cores 3,4.
- Wall is measured from a timestamp written after the bench lock is acquired;
  RSS is `wait4 ru_maxrss`.  Variance: T=1 0.10%, T=2 0.90%.
- Raw data: `bench/results/mt/final/ab-t2-skew/` (`results.json`, per-run
  UART/stdout/stderr, `report.md`).
- M2 binary: `out/mt/npc_t2_skew_clang` sha
  `2eb2d35b0a5e51a15ed01f9ce20fa22606b4124404da37c76cd7a6a9e2979ccb`
  (copy under `out/mt/m2_t2_skew/`), model
  `out/mt/model_t2_skew` sha `cadc3053...`, stats `5fb07fd0...`
  (26 cross fields, 51 pairs, owner map 794x0 + 1x1).
  P7 flags are declared in `final/m2_t2_skew.build.meta`, transcribed from
  M2's STATUS reproduction command; the model source contains the
  `inputs_dirty_` lazy-pre path.

## Final table

Every ratio is a speedup (`base / this build`).  `vs T=1` uses the published
clang plain P7 baseline 3.9015 s.  `vs V` uses Verilator at the same T
(T=1 12.76, T=2 9.68, T=4 7.01).  Rows marked M2 use M2's measured medians
(the same binaries; M3's independent skew A/B is the skew row).

| build | compiler | T | wall min/med/max s | vs T=1 | vs V same T | RSS KiB | .text B | golden | note |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| frozen T=1 | clang 23 `-O3` | 1 | 3.9015 (published) | 1.000x | 3.270x | 136,084 | 1,017,687 | PASS | Gate baseline |
| frozen T=1 | clang 23 `-O3` | 1 | 3.903/3.904/3.907 | 1.000x | 3.268x | 136,056 | 1,017,687 | PASS | M3 final A/B |
| frozen T=1 (reference) | GCC 16 PGO | 1 | 2.9758 (published) | 1.311x | 4.288x | 136,520 | 1,451,865 | PASS | workload-specific |
| **T=2 best skew (794+1)** | **clang 23 `-O3`** | 2 | **4.976/5.002/5.021** | **0.780x** | 1.935x | 136,152 | 1,049,879 | **PASS** | M3 final A/B; M2 5.024 |
| T=2 K=64 atomic poll | clang 23 `-O3` | 2 | 10.858/10.871/10.944 | 0.359x | 0.890x | 136,332 | 1,320,775 | PASS | M2 |
| T=2 K=64 bitmap defer | clang 23 `-O3` | 2 | 11.617/11.640/11.681 | 0.335x | 0.832x | — | 1,310,455 | PASS | M2 |
| Verilator | Verilator | 2 | 9.68 (3 rounds) | 0.403x | 1.000x | 139,268 | 1,906,476 | PASS | M1 corrected |
| Verilator | Verilator | 4 | 7.01 (3 rounds) | 0.557x | 1.000x | 139,268 | 1,906,476 | PASS | M1 corrected |
| GSIM | GSIM | 1 | 2.870 | 1.359x | 2.443x vs V4 | — | — | PASS | reference |
| MT T=4 | — | 4 | not built | — | — | — | — | — | stop rule |
| MT T=8 | — | 8 | not built | — | — | — | — | — | stop rule |
| GCC PGO + MT | — | — | not produced | — | — | — | — | — | M2 stopped |

M3's skew A/B is 5.002 s (min 4.976, max 5.021) versus M2's own 5.024 s
(4.996/5.024/5.041); the two agree within 0.5%.

## Golden evidence (final A/B, all 3 rounds)

| point | cycles | trap | PC | code | UART bytes | UART sha256 |
|---|---:|---|---|---:|---:|---|
| T=1 clang | 1,510,403 | good | `0x80003aa6` | 0 | 513 | `0a299bbf...` |
| T=2 skew | 1,510,403 | good | `0x80003aa6` | 0 | 513 | `0a299bbf...` |

Both points also pass the 200k prefix (`1d40202d...`, 80 B) in the earlier M2
checks; the final A/B compares the full image every round.

## Decomposition (from M2 stats/STATUS)

| build | cross fields | cross pairs | exchange / RMW | pending line | barrier | passes |
|---|---:|---:|---|---|---|---|
| T=2 best skew | **26** | 51 | not separately instrumented | — | 477 ns/call, 3.17 calls/cycle (poll-model diagnostics) | not separately instrumented |
| T=2 K=64 atomic poll | 2,810 | 17,851 | 14.7 exchange + 22.0 fetch_or / cycle | — | 477 ns/call, 3.17 calls/cycle (~1.5 s full image, 40% of prefix) | 2.04 / cycle |
| T=2 K=64 bitmap defer | 2,810 | 17,851 | 0 RMW | 13.0 stores + 13.0 loads / cycle | 477 ns/call, 3.17 calls/cycle | 2.04 / cycle |

The skew map removes almost all cross traffic (26 fields), yet is still
0.78x: the fixed 2-thread synchronization cost (barrier and step machinery)
plus the T=1 code's single-thread efficiency dominate.  Replacing atomics with
the bitmap does not help (11.64 s), and making cross fields plain saves only
9.6% on K=64 (9.825 vs 10.871 s).  The design is
**communication/synchronization-bound**; the EIR group granularity is too
coarse to amortize it.

## G1 coverage

| T | prefix | full | status |
|---:|---|---|---|
| 1 | PASS | PASS | covered |
| 2 | PASS | PASS | covered (skew / K=64 poll / bitmap) |
| 4 | not built | not built | **NOT COVERED (stop rule)** |
| 8 | not built | not built | **NOT COVERED (stop rule)** |

T=4/T=8 and GCC PGO + MT were not built; no G1 claim is made for them.

## Reproduction

```sh
flock /home/abc/gsim-probe/build.lock bash -c '
  cd /home/abc/gsim-sv-proto-m3 &&
  python3 bench/mt/ab_mt.py --rounds 3 --best-t 2 --no-verilator \
    --proto clang:1=out/mt/npc_t1 \
    --proto skew:2=out/mt/m2_t2_skew/npc_t2_skew_clang \
    --proto-meta skew:2=bench/results/mt/final/m2_t2_skew.build.meta \
    --proto-stats skew:2=bench/results/mt/final/m2_t2_skew.stats.json \
    --out-dir bench/results/mt/final/ab-t2-skew'
```
