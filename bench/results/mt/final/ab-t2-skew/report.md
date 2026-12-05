# MT fair A/B

- status: **ok**
- created: 2026-12-05T18:20:19.454777+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- lock: `/home/abc/gsim-probe/bench.lock`; one simulator at a time
- rounds: 3; full image
- published T=1 references: clang++ 3.901 s (Gate), g++ 4.179 s, gcc-pgo 2.976 s (workload-specific)
- references: GSIM 2.870 s, Verilator T=4 7.010 s

## Verilator build verification

| T | binary sha256 | declared --threads | meta sha256 | ok |
|---:|---|---|---|---|

## P7 flag verification

| point | source flags | lazy-pre | commit-changed | ok |
|---|---|---|---|---|
| clang-t1 | `--cap 192 --activation maskor --dirty-regs --lazy-pre --commit-changed -O3 -std=c++17` | yes | yes | yes |
| skew-t2 | `--cap 192 --activation maskor --dirty-regs --lazy-pre --commit-changed --threads 2 --mt-absorb poll --partition bench/mt/owner_map_t2_skew.json -O3 -std=c++17 -pthread -latomic` | yes | yes | yes |

## Decomposition (M2 stats)

| point | T | cross fields | cross pairs | classes | inbox words/pad | exchange | fetch_or/RMW | pending line | barrier ns | passes | pass hist |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|
| clang-t1 | 1 | None | None | - | None/None | None | None | None | None | None | - |
| skew-t2 | 2 | 26 | 51 | {"0":26} | 13/16 | None | None | None | None | None | - |

## Timing

| point | compiler | T | cores | wall min | wall median | wall max | var % | user s | sys s | RSS KiB | vs V T1 | vs V same T | vs published | scaling | user/wall | wall/user | lock wait | golden |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| clang-t1 | clang++ | 1 | 3 | 3.903 | 3.904 | 3.907 | 0.10 | 3.837 | 0.052 | 136056 | 1017687 | 8982885 | - | - | 0.999x | 1.000x | 0.98 | 1.018 | 0.00 | ok |
| skew-t2 | clang++ | 2 | 3,4 | 4.976 | 5.002 | 5.021 | 0.90 | 9.859 | 0.056 | 136152 | 1049879 | 9048317 | - | - | 0.780x | 0.781x | 1.97 | 0.507 | 0.00 | ok |

## Gate view

- clang++ T=1: 3.904 s; 1.000x vs same-compiler T=1; 0.999x vs published 3.901 s; 0.735x vs GSIM 2.870 s
- clang++ T=2: 5.002 s; 0.781x vs same-compiler T=1; 0.780x vs published 3.901 s; 0.574x vs GSIM 2.870 s
- Gate (clang plain): T=4 <= 3.9015/1.8 = 2.167 s
- gate ladder vs measured clang T=1 (3.904 s): 1.80x -> 2.169 s, 1.98x -> 1.972 s
- GSIM single-thread reference: 2.870 s; Verilator T=4 reference: 7.010 s

## Final table

Only the M2-selected thread count is in the main table; other T>1 points are in the appendix.  `vs T=1` uses the published clang plain 3.9015 s; `vs V` uses the measured Verilator point at the same T or the published reference (12.76 / 9.68 / 7.01 s).

| build | compiler | T | wall min/med/max s | vs T=1 | vs V same T | RSS KiB | .text B | golden | note |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| frozen T=1 clang plain (published) | clang++ | 1 | 3.901/3.901/3.901 | 1.000x | 3.271x | 136084 | 1017687 | published | Gate baseline, P6 |
| frozen T=1 GCC PGO (published) | g++ (PGO, workload-specific) | 1 | 2.976/2.976/2.976 | 1.311x | 4.288x | 136520 | 1451865 | published | release alt, P6 same-day |
| clang-t1 | clang++ | 1 | 3.903/3.904/3.907 | 0.999x | 3.268x | 136056 | 1017687 | ok |  |
| skew-t2 | clang++ | 2 | 4.976/5.002/5.021 | 0.780x | 1.935x | 136152 | 1049879 | ok | best T |
| GSIM | GSIM | 1 | 2.870/2.870/2.870 | 1.359x | 2.443x | - | - | reference | P6 |

- GCC PGO + MT at T=2: **not produced** (no PGO MT binary); release alt not evaluated.

## Sanity and retries

- variance threshold: 3.0%; retries per point: 1
- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15

## Order

clang-t1, skew-t2

## Reproduce

```sh
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/final/ab-t2-skew/batch-1/clang-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1 /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/final/ab-t2-skew/batch-1/clang-t1/run1/uart.bin'
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/final/ab-t2-skew/batch-1/skew-t2/run1/stdout.start; exec taskset -c 3,4 /home/abc/gsim-sv-proto-m3/out/mt/m2_t2_skew/npc_t2_skew_clang /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/final/ab-t2-skew/batch-1/skew-t2/run1/uart.bin'
```
