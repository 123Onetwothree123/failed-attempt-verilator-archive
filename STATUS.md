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
| cross-edge pair (fetch_or) | 6.44 ns/edge, +1.71 s at 174.8/phase | `cross_edge/summary.csv` |
| cross-edge 4-thread spread | 14.66 ns/edge, 2.58 us/phase, +3.88 s | same |
| corrected T=4 serial / commit4 | 4.65 s (1.08x) / 4.24 s (1.18x) pair; 6.83/6.41 s spread | `cross_edge/correction.json` |

## Verdict

The g192 scan selects **block-cyclic K=64, run r -> slice r%4** (64 runs of
12-13 groups, slice counts 199/199/199/198, owner SHA `ddfdb34a...`). The
barrier/pass model alone predicts 2.95 s pre-elided (1.70x) or 2.53 s with a
4-thread commit (1.98x). **The measured cross-slice edge cost invalidates
that prediction:** 6.44 ns/edge for the producer fetch_or pair and 14.66 ns/edge
in the four-thread steady state, so 174.8 edges/phase adds 1.71-3.88 s. The
corrected T=4 is 4.65 s (1.08x) serial or 4.24 s (1.18x) commit4 in the
optimistic case, and 6.83 s (0.74x) / 6.41 s (0.78x) in the four-thread
steady state. **G2 is not met; the MT design is communication-bound and loses
to the 5.019 s single-thread model in the steady-state case.**

**Recommendation: stop the current K=64 design.** Batching the inbox alone is
not enough (the field line transfers remain); M2 needs ~10x fewer cross-slice
edges (much coarser slices) or a different execution model, and must first
prototype one real cross-slice edge in the generated model. The owner array is
published for reference, but do not start a full M2 build expecting 1.7x.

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
