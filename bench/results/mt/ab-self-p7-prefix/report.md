# MT fair A/B

- status: **ok**
- created: 2026-12-05T17:44:54.775434+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- lock: `/home/abc/gsim-probe/bench.lock`; one simulator at a time
- rounds: 3; 200000 cycles
- published T=1 references: clang++ 4.583 s, g++ 5.063 s
- references: GSIM 2.870 s, Verilator T=4 7.010 s

## Verilator build verification

| T | binary sha256 | declared --threads | meta sha256 | ok |
|---:|---|---|---|---|

## P7 flag verification

| point | source flags | lazy-pre | commit-changed | ok |
|---|---|---|---|---|
| prototype-t1 | `--cap 192 --activation maskor --dirty-regs --lazy-pre --commit-changed -O3 -std=c++17` | yes | yes | yes |

## Timing

| point | compiler | T | cores | wall min | wall median | wall max | var % | user s | sys s | RSS KiB | vs V T1 | vs V same T | vs published | scaling | user/wall | wall/user | lock wait | golden |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| prototype-t1 | clang++ | 1 | 3 | 0.562 | 0.562 | 0.571 | 1.70 | 0.503 | 0.052 | 135928 | - | - | - | 1.000x | 0.88 | 1.136 | 0.00 | ok |

## Gate view

- clang++ T=1: 0.562 s; 1.000x vs same-compiler T=1

## Sanity and retries

- variance threshold: 3.0%; retries per point: 1
- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15

## Order

prototype-t1

## Reproduce

```sh
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-prefix/batch-1/prototype-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1 /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin 200000 --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-p7-prefix/batch-1/prototype-t1/run1/uart.bin'
```
