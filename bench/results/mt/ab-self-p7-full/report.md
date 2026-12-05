# MT fair A/B

- status: **ok**
- created: 2026-12-05T17:55:24.719348+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- lock: `/home/abc/gsim-probe/bench.lock`; one simulator at a time
- rounds: 3; full image
- published T=1 references: clang++ 3.901 s (Gate), g++ 4.179 s, gcc-pgo 2.976 s (workload-specific)
- references: GSIM 2.870 s, Verilator T=4 7.010 s

## Verilator build verification

| T | binary sha256 | declared --threads | meta sha256 | ok |
|---:|---|---|---|---|
| 1 | `387dc87b7f41e74e` | None | `387dc87b7f41e74e` | yes |

## P7 flag verification

| point | source flags | lazy-pre | commit-changed | ok |
|---|---|---|---|---|
| clang-t1 | `--cap 192 --activation maskor --dirty-regs --lazy-pre --commit-changed -O3 -std=c++17` | yes | yes | yes |
| gcc-t1 | `--cap 192 --activation maskor --dirty-regs --lazy-pre --commit-changed -O3 -std=c++17` | yes | yes | yes |

## Timing

| point | compiler | T | cores | wall min | wall median | wall max | var % | user s | sys s | RSS KiB | vs V T1 | vs V same T | vs published | scaling | user/wall | wall/user | lock wait | golden |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| clang-t1 | clang++ | 1 | 3 | 3.909 | 3.910 | 3.928 | 0.49 | 3.854 | 0.052 | 135956 | 3.248x | 3.248x | 0.998x | 1.000x | 0.98 | 1.016 | 0.00 | ok |
| gcc-t1 | g++ | 1 | 3 | 4.114 | 4.151 | 4.155 | 1.01 | 4.085 | 0.052 | 136352 | 3.060x | 3.060x | 1.007x | 1.000x | 0.99 | 1.013 | 0.00 | ok |
| verilator-t1 | Verilator | 1 | 3 | 12.660 | 12.701 | 12.701 | 0.32 | 12.627 | 0.044 | 139200 | 1.000x | 1.000x | - | 1.000x | 1.00 | 1.004 | 0.00 | ok |

## Gate view

- clang++ T=1: 3.910 s; 1.000x vs same-compiler T=1; 3.248x vs Verilator T=1; 0.998x vs published 3.901 s; 0.734x vs GSIM 2.870 s
- g++ T=1: 4.151 s; 1.000x vs same-compiler T=1; 3.060x vs Verilator T=1; 1.007x vs published 4.179 s; 0.691x vs GSIM 2.870 s
- Verilator T=1: 12.701 s; 3.248x vs clang-t1 (clang++); 3.060x vs gcc-t1 (g++)
- Gate (clang plain): T=4 <= 3.9015/1.8 = 2.167 s
- gate ladder vs measured clang T=1 (3.910 s): 1.80x -> 2.172 s, 1.98x -> 1.975 s
- GSIM single-thread reference: 2.870 s; Verilator T=4 reference: 7.010 s

## Sanity and retries

- variance threshold: 3.0%; retries per point: 1
- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15

## Order

clang-t1, gcc-t1, verilator-t1

## Reproduce

```sh
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-full/batch-1/clang-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1 /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-full/batch-1/clang-t1/run1/uart.bin'
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-full/batch-1/gcc-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1_gcc /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-full/batch-1/gcc-t1/run1/uart.bin'
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-full/batch-1/verilator-t1/run1/stdout.start; exec taskset -c 3 /home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin'
```
