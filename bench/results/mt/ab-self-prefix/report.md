# MT fair A/B

- status: **ok**
- created: 2026-12-05T16:47:06.774101+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- lock: `/home/abc/gsim-probe/bench.lock`; one simulator at a time
- rounds: 2; cycles: 200000
- published Stage 4b T=1 reference: 5.024 s

## Verilator build verification

| T | binary sha256 | declared --threads | meta sha256 | ok |
|---:|---|---|---|---|

## Timing

| point | T | cores | wall min | wall median | wall max | var % | user s | sys s | RSS KiB | vs proto T1 | vs V T1 | vs V same T | scaling | user/wall | wall/user | lock wait | golden |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| prototype-t1 | 1 | 3 | 0.723 | 0.726 | 0.729 | 0.80 | 0.659 | 0.052 | 136388 | 1.000x | - | - | 1.000x | 0.91 | 1.102 | 16.44 | ok |

## Gate view

- prototype T=1: 0.726 s; 1.000x vs proto T=1; 6.917x vs published 5.024 s

## Sanity and retries

- variance threshold: 3.0%; retries per point: 1
- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15

## Order

prototype-t1

## Reproduce

```sh
flock /home/abc/gsim-probe/bench.lock -c date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-prefix/batch-1/prototype-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1 /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin 200000 --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-prefix/batch-1/prototype-t1/run1/uart.bin
```
