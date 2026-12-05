# Prototype pipeline probe (invalid; not an A/B result)

This directory is a smoke test of the G3 prototype build/run path, not a valid
A/B measurement. It exists to prove the runner can generate, compile, launch,
capture, and hash a G2 model end to end.

## Inputs

| Item | Value |
|---|---|
| IR | `/home/abc/gsim-sv-proto/out/npc_fallback.ir.json` |
| IR sha256 | `6663301398985dcdd75817dee068ecf0a8c79b705115682aab5f74cce13df83a` |
| Harness | `/home/abc/gsim-sv-proto/bench/npc_main.cpp` |
| Generator | lead's `gen/` snapshot (2026-12-05 15:30) plus local guards for undriven outputs |
| Compiler | `g++ (GCC) 16.2.1 20260810` |
| Flags | `-O3 -std=c++17` |
| Max supernode | 35 |
| Build signature | `c032803671ea7516902bd9de34e17f5c985c007f409b807c3474df9e0fb82c63` |
| Model source | 14,055,589 B in 1 `*.cpp` |
| Sim `.text` | 2,822,784 B |
| Image | `microbench-riscv64gc-npc.bin`, sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9` |

The local generator guards only replace an undriven top-level output with `0`.
They are not committed. The current lead `gen/codegen.py` snapshot rejects
widths above 64, so a valid NPC model is still pending G2/G1 integration.

## Probe run (capped, no trap)

| Cycles cap | Wall s | User s | Cycles | Halt PC | UART result |
|---:|---:|---:|---:|---|---|
| 2,000,000 | 51.867 | 51.764 | 2,000,000 | none | MicroBench FAIL (`sieve`) |

Command:

```sh
python3 bench/run_one.py --name proto-35 \
  --image /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin \
  --repeat 1 --cpus 2 --timeout 150 \
  --out-dir bench/results/proto-probe/proto-35 \
  --json bench/results/proto-probe/proto-35/run.json \
  --sim-exe /tmp/opencode/proto_full/npc_proto \
  --model-dir /tmp/opencode/proto_full/model \
  -- /tmp/opencode/proto_full/npc_proto '{image}' 2000000
```

The model reaches `MicroBench FAIL` (all tests except `sieve` pass) but never
asserts `trap_valid`, so the harness runs to the cycle cap. The run is therefore
invalid for the correctness gate and its wall time is not a speedup claim.
Raw UART, stdout, and stderr are under `proto-35/proto-35_run1/`.
