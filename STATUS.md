# M1 status

Branch: `m1-design`. Worktree: `/home/abc/gsim-sv-proto-m1`.
Base `47c82eb`; branch HEAD is the last commit on `m1-design` (see
`git log --oneline -1`), pushed to `origin/m1-design`. Design and all
measurements in `MT-DESIGN.md`.

## Delivered

| item | path | state |
|---|---|---|
| design + measurements | `MT-DESIGN.md` | complete |
| trace instrumentation (measurement only) | `gen/eir/codegen.py --profile-mt` | default output byte-identical |
| trace parser / settle summary | `bench/mt/trace_active.py` | complete |
| DAG / field / wave analysis | `bench/mt/dag.py` | complete |
| partition replay + wall model | `bench/mt/sim_partition.py` | complete |
| cross-slice field counts | `bench/mt/partition_fields.py` | complete |
| barrier microbench | `bench/mt/barrier_bench.cpp` | complete |
| Verilator MT baseline | `bench/mt/verilator_mt.sh` | T=1/2/4/8 built and run, golden |
| raw traces / models | `out/mt/` | 605 MB, gitignored |
| summaries / CSVs / logs | `bench/results/mt/` | committed |

## Core numbers

| quantity | value | source |
|---|---:|---|
| settle passes, frozen model | 1 pass, 100% of pre and post calls | `trace_summary_{prefix,full}.json` |
| reverse activations / leftover bits | 0 / 0 | same |
| pre-edge op share | 0.0033% | same |
| post-edge groups/cycle | 103.4 (p50 67, p90 237) | same |
| DAG levels / max level width / components | 90 / 24 / 1 | `dag.json` |
| max fanout / fanin | 159 (g135) / 26 (g45) | `dag.json` |
| wave count at 320 ops/thread (T=4) | 115 | `dag.json` |
| dynamic critical path, mean/p90 | 2,292 / 4,010 ops | `partition_sim.json` |
| barrier, spin+yield T=2/T=3 | 98 / 165 ns | `barrier_summary.csv` |
| barrier, T=4 dedicated | not measurable (3-core limit), 220 ns used | — |
| Verilator MT T=1/2/4/8 (same cores 3/4/5) | 12.60 / 9.64 / 7.40 / 7.47 s | `verilator/*.run.csv` |
| predicted GSIM T=2/4/8 (B) | 5.42 / 5.07 / 5.34 s | `partition_sim.json` |
| predicted speedup T=2/4/8 (B) | 1.13x / 1.20x / 1.15x | same |
| best one-pass bound (gates, T=4 / T=8) | 4.81 s (1.27x) / 4.24 s (1.44x) | `partition_sim.json` |

## Verdict

Option A is dead (90 levels, 115 waves at T=4). Option C is dead (one
component). Option B is implementable but its measured best is 1.20x at T=4
(5.07 s) with the optimistic same-pass absorption and a 220 ns barrier; the
one-pass fine-grained gate bound is 1.27x (4.81 s). Both are below the
program's 1.3x stop rule. Recommendation: report the negative result; do not
build the full MT product unless the lead overrides the stop rule or funds
option D (fine-grained wavefront), whose optimistic bound is also only 1.27x
at T=4 (1.44x at T=8, but T=8 needs 8 dedicated cores).

## Caveats / unfinished

- M1 was restricted to cores 3/4/5. T=4/T=8 barrier and Verilator runs are
  oversubscribed (4/8 threads on 3 cores); T=4 barrier is extrapolated at
  220 ns. M2/M3 must re-measure on 4+ dedicated cores (`3,4,5,8`).
- The partition replay uses the 200 k-cycle trace and extrapolates per-cycle
  means to 1.514 M cycles. The full-image count trace validates the per-cycle
  op/group averages (25,018.5 vs 25,081.6 ops/cycle).
- The wall model does not charge cross-core cache-line traffic for cross-slice
  fields and inbox words. That cost is positive, so the predictions are
  optimistic.
- The Verilator T=8 binary is byte-identical to T=4 (same sha), i.e. the design
  exposes at most four mtasks; T=8 adds no parallelism.
- The ysyx NPC generated config was restored to `CONFIG_SIM_THREADS=1` after the
  MT builds; the original single-thread binary sha is unchanged
  (`387dc87b...`) and still runs golden.
- M1 did not implement any parallel model (out of scope).

## Commands

See `MT-DESIGN.md` section 13. Every build/benchmark ran under
`flock /home/abc/gsim-probe/build.lock`, one at a time, on cores 3/4/5; the
single-thread baseline on core 3 passed `wall/user = 1.007`.
