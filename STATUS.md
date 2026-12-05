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
| T=1 baseline | 5.024 s (Stage 4b gate) | Stage 4b |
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

## Verdict

The g192 scan selects **block-cyclic K=64, run r -> slice r%4** (64 runs of
12-13 groups, slice counts 199/199/199/198, owner SHA
`ddfdb34a...`). With the measured 215 ns T=4 barrier and a serial commit,
T=4 is 3.44 s raw (1.46x vs 5.024 s) or 2.95 s with the empty pre settle
elided (1.70x); a 4-thread commit gives 2.53 s pre-elided (1.98x). G2
(3.4 s) is met with the pre-elision or parallel commit; the raw serial point
misses by 1.3%. G3 is met against Verilator T=4 7.01 s.

**M2 should use the owner array** (`bench/mt/partitions.json` or
`owner_map_t4_k64.json`), not a K number: M2's `--partition blockcyclic`
interprets its argument as run length, while M1's K is the number of runs.

## Caveats

- `OP_NS=0.1322`, `PRE_NS=111`, `COMMIT_NS=366` are calibrated to the Stage 4b
  5.024 s target; the same-day core-3 T=1 run is in progress. If it differs,
  scale `OP_NS` by the wall ratio; the K ranking does not change.
- The wall model does not charge cross-slice cache-line traffic. K=64 has
  3,835 cross fields (vs 1,950 contiguous) and 174.8 cross activations/phase;
  a 5 ns/edge marginal cost adds ~1.3 s over the image and would erase the G2
  margin. Prototype one real edge before M2 commits.
- T=8 needs eight dedicated cores and is extrapolated; T=4 is the best thread
  count. T=2/T=8 also select K=64 but are slower.
- The g320 sections in `MT-DESIGN.md` are historical; do not use their
  numbers for M2.

## Commands

See `MT-DESIGN.md` section 13 and section 0. Builds under
`flock /home/abc/gsim-probe/build.lock`, timing under
`flock /home/abc/gsim-probe/bench.lock`; analysis on core 9.
