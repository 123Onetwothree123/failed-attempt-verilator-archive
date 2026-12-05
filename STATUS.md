# M1 status

Branch: `m1-design`. Worktree: `/home/abc/gsim-sv-proto-m1`.
Merged `origin/master` `ed41747` (P7 lazy-pre + commit-changed) on top of
`fd66455` (P6 clang baseline). Branch HEAD is the last commit (see
`git log --oneline -1`), pushed to `origin/m1-design`. Current design:
`MT-DESIGN.md` section 0; sections 1-13 are the historical g320 study.

## Delivered

| item | path | state |
|---|---|---|
| current design (clang+P7, g192) | `MT-DESIGN.md` section 0 | complete |
| **final T=4 owner map** | `bench/results/mt/owner_map_t4_k64_widefix.json` / `.txt` | **published** |
| partition table for M2 | `bench/mt/partitions.json` (T=4 widefix) | published |
| P7 profile instrumentation | `gen/eir/codegen.py --profile-mt` | P7 merge, maskor `_t` verified |
| P7 activity semantics | `bench/mt/compare_traces.py` | PASS, identical counters |
| K rescan clang+P7 | `bench/results/mt/partition_sim_p7.json` | K=64 unchanged |
| clang real-layout cross bench | `bench/results/mt/cross_edge/real_raw_clang.csv` | complete |
| barrier clang | `bench/results/mt/barrier_t4_clang_summary.csv` | T=4 222 ns |
| raw traces / models | `out/mt/*g192*` | gitignored |
| summaries / CSVs | `bench/results/mt/` | committed |

## Core numbers (clang 23 + P7, g192)

| quantity | value | source |
|---|---:|---|
| T=1 clang+P7 (clean, core 3) | **3.902 s** (3.899/3.902/3.913) | `g192_p7_clang_t1.*` |
| T=1 user / wall-user | 3.848 s / 1.014 | same |
| model source sha | `da14bec0...` (P7 gate model) | `model_g192_p7` |
| `.text` | 1,071,733 B | `size` |
| GCC 16 / clang non-P7 | 5.063 / 4.583 s | P6/P7 reports |
| P7 vs pre-P7 trace | identical (all counters) | `compare_traces.py` |
| calibration | OP 0.1181 ns, PRE 2 ns, COMMIT 36 ns | fit 3.902 (<0.1%) |
| K selected | **64 unchanged** | `partition_sim_p7.json` |
| K=64 base pre-elided | 2.305 s, **1.99x**; raw 2.644 s, 1.73x | same |
| K=64 post passes / barrier | 2.429/step; **0.817 s** | same |
| K=64 work / serial | 1.434 s / 0.058 s | same |
| widefix K=64 | 2.443 s, 1.88x (+0.14 s); wide cross fields 0 | `owner_map_t4_k64_widefix.json` |
| barrier T=4 clang | 222 ns (0), 624 ns (250 ops) | `barrier_t4_clang_summary.csv` |
| cross clang real layout | 2.102 us/phase; extra **1.787** (edge 0.948 + drain 0.839) | `real_raw_clang.csv` |
| corrected T=4 (full/opt/edge) | 5.011 / 3.999 / 3.740 s | `correction_p7.json` |

## T=2 / T=4 Pareto (M2-calibrated cross cost)

M2's measured T=2 poll is **10.871 s (0.36x)** for K=64 with 2,810 cross
fields; the pre-P7 skew (26 fields) prefix is 0.777 vs T=1 0.716 (1.09x). The
model is calibrated to that point: **3.029 ms per cross field** over the full
image (2.0 ns/field/cycle), not the optimistic 2.1 us/phase microbench.

| case | cross fields | predicted wall | speedup |
|---|---:|---:|---:|
| **T=2 best: 794+1 skew** | **26** | **3.93 s** | **0.99x** |
| T=2 cut792 | 30 | 3.95 s | 0.99x |
| T=2 balanced cut72 | 548 | 4.97 s | 0.78x |
| T=2 K=64 (measured) | 2,810 | 10.87 s | 0.36x |
| T=4 best: cuts 8/760/776 | 394 | 5.59 s | 0.70x |
| T=4 balanced: 152/664/744 | 986 | 5.69 s | 0.69x |
| T=4 K=64 | 3,783 | 13.82 s | 0.28x |

T=2 best is the serial 794+1 skew at **0.99x**; every real split loses.
**T=2 cannot reach 1.2x; it is communication-bound.** For T=4, of 18,429
contiguous triples, 3,332 have static balance <1.5 and only 6 have cross
fields <500; the minimum cross at balance <1.5 is **1,421**, and the minimum
balance at cross <500 is **3.56**. There is no partition with cross<500 and
balance<1.5, so T=4 1.8x is unreachable; the best T=4 is 5.59 s (0.70x).
**MT stops.**

## Verdict

K remains **64** under clang+P7: 2.305 s pre-elided (1.99x), the best of
K=16/32/48/64/96. The barrier is 0.817 s (35% of the base); the 1.8x target
(2.546 s) and the 1.98x point (2.315 s) are met **before** cross-slice
traffic; a 2.10 s target is not met even then. The measured clang real-layout
cross cost (1.787 us/phase = 2.71 s) raises T=4 to 5.01 s full / 4.00 s
optimized drain / 3.74 s edge-only, so **G2 is not met and the design is
communication-bound**. The K=64 widefix owner is the final file for M2
(0.14 s slower than the base, but both wide fields are intra-slice). Class-1
warning: 25 cross 16-byte fields, 3.4% of pair activations; the top two 66-bit
fields are hot. Stop the current T=4 design or reduce cross-slice edges by
~10x.

## Caveats / unfinished

- P7 flags are opt-in; the profile model forces the pre settle on (2 records
  per cycle). Lazy-pre only skips an empty pre, and the P7 prefix counters are
  identical to the pre-P7 trace.
- The K scan uses the 200 k trace extrapolated to 1.514 M cycles; the full
  count trace validates the per-cycle means.
- The cross cost is measured on the K=64 base owner; the widefix has 178 vs
  175 cross edges, so its correction is ~2% larger (5.149/4.137/3.878 s).
- The 1.8x/2.10 numbers in the request are inconsistent (4.583/1.8 = 2.546 s,
  not 2.10 s); both targets are reported above.
- The ysyx NPC generated config is restored to `CONFIG_SIM_THREADS=1`; the
  original binary is unchanged and golden.

## Commands

Builds under `flock /home/abc/gsim-probe/build.lock`, timing under
`flock /home/abc/gsim-probe/bench.lock`; analysis on core 9. Current T=1:
`clang++ -O3 -std=c++17` on `out/mt/model_g192_p7` with
`--dirty-regs --activation=maskor --lazy-pre --commit-changed`.
