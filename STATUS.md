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
| partition replay + wall model | `bench/mt/sim_partition.py` | contiguous, block-cyclic, stratified, hot |
| cross-slice field counts | `bench/mt/partition_fields.py` | owner maps supported |
| barrier microbench | `bench/mt/barrier_bench.cpp` | complete |
| Verilator MT baseline | `bench/mt/verilator_mt.sh` | corrected `--threads 4/8`, golden |
| raw traces / models | `out/mt/` | 1.2 GB, gitignored |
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
| barrier, T=4 dedicated | not measured, 220 ns used | — |
| Verilator MT T=1/2/4/8 | 12.60 / 9.68 / 7.01 / 6.97 s | `verilator/*.run.csv` |
| Verilator speedup T=1/2/4/8 | 1.00 / 1.30 / 1.80 / 1.81 x | same |
| Verilator threads / mtasks | 4/45, 8/93 (shas differ) | `verilator/t{4,8}.build.meta` |
| contiguous active_bal T=4 | 5.07 s, 1.20x raw; 4.63 s, 1.32x pre-elided | `partition_sim.json` |
| **block-cyclic K=32 T=4** | **4.04 s, 1.51x raw; 3.60 s, 1.70x pre-elided** | same |
| block-cyclic K=4 T=2 | 4.47 s, 1.37x raw; 4.21 s, 1.45x pre | same |
| block-cyclic K=32 T=8 | 4.79 s, 1.28x raw; 4.05 s, 1.51x pre | same |
| block-cyclic K=32 cross fields | 3,169 (3,146 <=64-bit, 21 class-1, 2 wide) | `partition_fields.json` |

## Verdict

Option A is dead (90 levels, 115 waves at T=4). Option C is dead (one
component). Block-cyclic ownership fixes the contiguous load imbalance:
T=4 K=32 is **1.51x raw / 1.70x pre-elided** (4.04/3.60 s), versus 1.20x/1.32x
for contiguous active_bal. G3 is comfortably met (GSIM 3.60-4.04 s vs
Verilator T=4 7.01 s); G2 (3.40 s) is missed by ~0.2 s in the optimistic
pre-elided model and more once the cross-slice cache traffic is charged.
**Recommendation: M2 uses block-cyclic K=32 at T=4** (K=4 at T=2, K=32 at
T=8). The earlier "1.32x at the stop boundary" conclusion is superseded.

## Caveats / unfinished

- Verilator build bug fixed: the first T=4/T=8 builds ran `make` under
  `taskset -c 3,4,5`, so `nproc`=3 and the Makefile clamped `SIM_THREADS` to 3
  (`--threads 3` in both logs, identical binaries). The wrapper now passes
  `NPROC_MAX=24`; corrected builds use `--threads 4/8`, have different shas and
  45/93 mtasks. T=8 uses 2x the CPU of T=4 for no wall gain, so the useful
  Verilator width is ~4.
- Timing runs now use `/home/abc/gsim-probe/bench.lock` and the per-T core
  sets: T=2 `3,4`, T=4 `3,4,5,8`, T=8 `3,4,5,8,9,10,11,12`; the wrapper waits
  for every target core to be idle. T=8 rounds 1/3 waited for an unrelated
  `npc` on core 11. Builds still use `build.lock` and cores 3/4/5.
- The partition replay uses the 200 k-cycle trace and extrapolates per-cycle
  means to 1.514 M cycles. The full-image count trace validates the per-cycle
  op/group averages (25,018.5 vs 25,081.6 ops/cycle).
- The wall model does not charge cross-core cache-line traffic. Block-cyclic
  K=32 has 3,169 cross-slice fields (vs 1,925 contiguous), so its 1.70x is
  more optimistic than the contiguous 1.32x. Prototype one real cross-slice
  edge before committing M2.
- The T=4 barrier is still extrapolated at 220 ns. K=32 pre-elided is 1.70x at
  220 ns, 1.52x at 300 ns and 1.35x at 400 ns; the 1.6x threshold needs the
  dedicated T=4 barrier <=262 ns. Measure it on cores 3,4,5,8 before M2
  commits.
- The ysyx NPC generated config was restored to `CONFIG_SIM_THREADS=1` after the
  MT builds; the original single-thread binary sha is unchanged
  (`387dc87b...`) and still runs golden.
- M1 did not implement any parallel model (out of scope).

## Commands

See `MT-DESIGN.md` section 13. Builds under
`flock /home/abc/gsim-probe/build.lock`, timing runs under
`flock /home/abc/gsim-probe/bench.lock`, one benchmark at a time. The
single-thread baseline on core 3 passed `wall/user = 1.007`.
