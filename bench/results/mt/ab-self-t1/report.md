# MT fair A/B

- status: **ok**
- created: 2026-12-05T17:04:14.809843+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- lock: `/home/abc/gsim-probe/bench.lock`; one simulator at a time
- rounds: 2; full image
- published Stage 4b T=1 reference: 5.024 s

## Verilator build verification

| T | binary sha256 | declared --threads | meta sha256 | ok |
|---:|---|---|---|---|
| 1 | `387dc87b7f41e74e` | None | `387dc87b7f41e74e` | yes |

## Timing

| point | T | cores | wall min | wall median | wall max | var % | user s | sys s | RSS KiB | vs proto T1 | vs V T1 | vs V same T | scaling | user/wall | wall/user | lock wait | golden |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| prototype-t1 | 1 | 3 | 5.023 | 5.026 | 5.029 | 0.11 | 4.967 | 0.050 | 136512 | 1.000x | 2.541x | 2.541x | 1.000x | 0.99 | 1.012 | 16.85 | ok |
| verilator-t1 | 1 | 3 | 12.738 | 12.769 | 12.801 | 0.50 | 12.703 | 0.054 | 139264 | 0.394x | 1.000x | 1.000x | 1.000x | 0.99 | 1.005 | 0.00 | ok |

## Gate view

- prototype T=1: 5.026 s; 1.000x vs proto T=1; 2.541x vs Verilator T=1; 1.000x vs published 5.024 s
- Verilator T=1: 12.769 s; prototype T=1 is 2.541x faster

## Sanity and retries

- variance threshold: 3.0%; retries per point: 1
- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15

## Order

prototype-t1, verilator-t1

## Reproduce

```sh
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-t1/batch-1/prototype-t1/run1/stdout.start; exec taskset -c 3 /home/abc/gsim-sv-proto-m3/out/mt/npc_t1 /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --uart-out /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-t1/batch-1/prototype-t1/run1/uart.bin'
flock /home/abc/gsim-probe/bench.lock -c 'date +%s.%N > /home/abc/gsim-sv-proto-m3/bench/results/mt/ab-self-t1/batch-1/verilator-t1/run1/stdout.start; exec taskset -c 3 /home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin'
```
