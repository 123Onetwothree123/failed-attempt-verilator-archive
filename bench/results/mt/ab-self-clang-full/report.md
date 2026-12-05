# MT fair A/B

- status: **ok**
- created: 2026-12-05T17:30:36.632888+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- lock: `/home/abc/gsim-probe/bench.lock`; one simulator at a time
- rounds: 2; full image
- published T=1 references: clang++ 4.583 s, g++ 5.063 s
- references: GSIM 2.870 s, Verilator T=4 7.010 s

## Verilator build verification

| T | binary sha256 | declared --threads | meta sha256 | ok |
|---:|---|---|---|---|
| 1 | `387dc87b7f41e74e` | None | `387dc87b7f41e74e` | yes |

## Timing

| point | compiler | T | cores | wall min | wall median | wall max | var % | user s | sys s | RSS KiB | vs V T1 | vs V same T | vs published | scaling | user/wall | wall/user | lock wait | golden |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| clang-t1 | clang++ | 1 | 3 | 4.610 | 4.633 | 4.656 | 1.00 | 4.565 | 0.060 | 136104 | 2.790x | 2.790x | 0.989x | 1.000x | 0.99 | 1.015 | 0.00 | ok |
| gcc-t1 | g++ | 1 | 3 | 5.075 | 5.098 | 5.122 | 0.93 | 5.035 | 0.056 | 136456 | 2.536x | 2.536x | 0.993x | 1.000x | 0.99 | 1.013 | 0.00 | ok |
| verilator-t1 | Verilator | 1 | 3 | 12.844 | 12.927 | 13.011 | 1.29 | 12.829 | 0.054 | 139268 | 1.000x | 1.000x | - | 1.000x | 0.99 | 1.008 | 0.00 | ok |

## Gate view

- clang++ T=1: 4.633 s; 1.000x vs same-compiler T=1; 2.790x vs Verilator T=1; 0.989x vs published 4.583 s; 0.619x vs GSIM 2.870 s
- g++ T=1: 5.098 s; 1.000x vs same-compiler T=1; 2.536x vs Verilator T=1; 0.993x vs published 5.063 s; 0.563x vs GSIM 2.870 s
- Verilator T=1: 12.927 s; 2.790x vs clang-t1 (clang++); 2.536x vs gcc-t1 (g++)
- GSIM single-thread reference: 2.870 s; Verilator T=4 reference: 7.010 s

## Sanity and retries

- variance threshold: 3.0%; retries per point: 1
- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15

## Order

clang-t1, gcc-t1, verilator-t1

## Reproduce

```sh
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-clang-full/batch-1/clang-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1 /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-clang-full/batch-1/clang-t1/run1/uart.bin'
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-clang-full/batch-1/gcc-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1_gcc /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-clang-full/batch-1/gcc-t1/run1/uart.bin'
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-clang-full/batch-1/verilator-t1/run1/stdout.start; exec taskset -c 3 /home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin'
```
