# M1 status

Branch: `m1-design`. Worktree: `/home/abc/gsim-sv-proto-m1`.
Base `47c82eb`; merged `origin/master` `7970ffd` (Stage 4b maskor + g192).
Branch HEAD is the last commit (see `git log --oneline -1`), pushed to
`origin/m1-design`. Current design and measurements: `MT-DESIGN.md` section 0;
sections 1-13 are the historical g320 study.

## Delivered

| item | path | state |
|---|---|---|
| current design (maskor + g192) | `MT-DESIGN.md` section 0 | complete |
| T=4 owner map (K=64, 795 entries) | `bench/results/mt/owner_map_t4_k64.{json,txt}`, `bench/mt/partitions.json` | **published** |
| partition replay + wall model | `bench/mt/sim_partition.py` | g192, block-cyclic K=8..64, commit c1/c4 |
| profile instrumentation | `gen/eir/codegen.py --profile-mt` | maskor `_t` path verified |
| maskor vs branch semantics | `bench/mt/compare_traces.py` | PASS, identical count traces |
| trace parser / DAG / fields | `bench/mt/{trace_active,dag,partition_fields}.py` | g192 outputs `*_g192*` |
| Verilator MT baseline | `bench/mt/verilator_mt.sh` | T=4 7.01 s (corrected), golden |
| barrier | `bench/mt/barrier_bench.cpp` | T=4 215.2 ns measured |
| raw traces / models | `out/mt/*g192*` | ~1.5 GB, gitignored |
| summaries / CSVs / logs | `bench/results/mt/` | committed |

## Core numbers (g192 + maskor)

| quantity | value | source |
|---|---:|---|
| T=1 baseline | **5.019 s** same-day (Stage 4b gate 5.024) | `t1_g192.run.csv` |
| groups / activity words | 795 / 100 | `dag_g192.json` |
| levels / max width / components | 91 / 26 / 2 (794+1) | same |
| value edges / max fanout / fanin | 4,356 / 161 (g198) / 36 (g656) | same |
| profile ops/cycle / active groups | 21,494 / 136.2 | `trace_summary_g192_full.json` |
| cross-group activations/cycle | 271.3 | same |
| settle passes | 1 pass 100%, 0 leftover, 0 reverse | same |
| cross-group (field, consumer) pairs | 14,593 | `dag_g192.json` |
| maskor vs branch count trace | identical | `compare_traces.py` |
| barrier T=4 dedicated | 215.2 ns (spin+yield) | `barrier_t4_summary.csv` |
| Verilator T=4 | 7.01 s (1.80x vs 12.60) | `verilator/t4.run.csv` |
| **block-cyclic K=64 T=4** | **raw 3.44 s, 1.46x; pre 2.95 s, 1.70x** | `partition_sim.json` |
| commit4 pre-elided T=4 | 2.53 s, 1.98x | same |
| K=64 T=2 / T=8 (pre) | 3.08 s (1.63x) / 3.33 s (1.51x) | same |
| cross fields K=64 T=4 | 3,835 (3,808 <=64, 25 class-1, 2 wide) | `partition_fields_g192.json` |
| cross-edge hot-line pair (lower bound) | 6.44 ns/edge, +1.71 s at 174.8/phase | `cross_edge/summary.csv` |
| **cross-edge real layout** | **1.960 us/phase total; 0.743 edge + 0.825 drain + 0.392 barrier** | `cross_edge/real_raw.csv`, `line_stats.json` |
| real extra over barrier | **1.568 us/phase** (174.7 edges, 45 field lines, 33 active words) | `correction.json` |
| corrected T=4 full drain | 5.324 s (0.94x) / 4.907 s (1.02x) | `correction_real.json` |
| corrected T=4 opt. drain / edge only | 4.329/3.912 s (1.16/1.28x) / 4.074/3.658 s (1.23/1.37x) | same |

## Verdict

The g192 scan selects **block-cyclic K=64, run r -> slice r%4** (64 runs of
12-13 groups, slice counts 199/199/199/198, owner SHA `ddfdb34a...`). The
barrier/pass model alone predicts 2.95 s pre-elided (1.70x) or 2.53 s with a
4-thread commit (1.98x). **The measured cross-slice edge cost invalidates that prediction.** The
hot-line pair gives 6.44 ns/edge (a lower bound); the **real layout**
(13 KB `inbox[4][4][104]`, 41 KB `fields[5201]`, 20 k-phase trace schedule)
gives **1.960 us/phase** total: 0.392 barrier + 0.743 edge + 0.825 drain. The
extra over the barrier is **1.568 us/phase**, above the 1.0 us failure
threshold; 174.8 edges/phase costs 2.37 s. Corrected T=4 is 5.324 s (0.94x)
serial / 4.907 s (1.02x) commit4 for the full drain, 4.329/3.912 s
(1.16/1.28x) with an optimized dirty-word drain, and 4.074/3.658 s
(1.23/1.37x) with zero drain. **G2 is not met in any case.**

**Recommendation: stop the current T=4 K=64 design.** The ~45 field lines per
phase are cheap; the 160 inbox-word exchanges and the per-edge fetch_or
dominate. Batching the inbox alone is not enough; M2 needs ~10x fewer
cross-slice edges (much coarser slices) or a different execution model. The
owner array remains published for reference, but do not start a full M2 build
expecting 1.7x.

## Caveats

- `OP_NS=0.1322`, `PRE_NS=111`, `COMMIT_NS=366` are calibrated to the 5.024 s
  target; the same-day core-3 T=1 run is **5.019 s** (wall/user 1.013), so the
  fit is exact within 0.1%.
- The cross-edge microbench measures 6.44 ns/edge (pair fetch_or) to
  14.66 ns/edge (four-thread spread). The pair's consumer starves (one mask),
  so 6.44 ns is a lower bound on the end-to-end cost; the four-thread spread
  is the steady-state estimate. The real design has 3,835 cross fields (larger
  footprint than the 4x4 microbench), so the cost is likely at the high end.
- The corrected T=4 predictions are 4.65/4.24 s (pair) and 6.83/6.41 s
  (four-thread) for serial/commit4; G2 is not met. See `MT-DESIGN.md` section
  0.5 and `bench/results/mt/cross_edge/correction.json`.
- T=8 needs eight dedicated cores and is extrapolated; T=4 is the best thread
  count. T=2/T=8 also select K=64 but are slower.
- The g320 sections in `MT-DESIGN.md` are historical; do not use their
  numbers for M2.

## Commands

See `MT-DESIGN.md` section 13 and section 0. Builds under
`flock /home/abc/gsim-probe/build.lock`, timing under
`flock /home/abc/gsim-probe/bench.lock`; analysis on core 9.
