# Stage 3 P4 build config: O3

- status: **PASS**
- created: 2026-12-05T13:30:40.289739+00:00
- kind: plain
- flags: `-O3 -std=c++17`
- model: `/home/abc/gsim-sv-proto-p4/out/stage3/base` (8365868 source bytes, 1 cpp / 1 h)
- binary: `/home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/O3/npc` (1480088 B, sha256 9f762bbac96db1b2)
- .text: 1410415 B
- compiler: g++ -- g++ (GCC) 16.2.1 20260810
- note: frozen chunk-4 model, plain -O3 gate candidate

## Compile

| step | wall s | user s | sys s | exit | log |
|---|---:|---:|---:|---:|---|
| compile | 59.793 | 58.521 | 1.106 | 0 | `/home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/isolated/O3/logs/compile.log` |

Compile CPU total: 59.627 s

## 200k prefix

- status: **PASS**
- bytes: 80 / 80 golden
- sha256: 1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274
- expected: 1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274
- first mismatch: None
- wall: 0.867 s (informational)

## Full-image A/B

- rounds: 3 (interleaved, `taskset -c 5`, same image)
- checks passed: True
- isolation: timing_valid=True, attempts=1
- max RSS: 136404 KiB

| simulator | wall median s | wall min/max s | cycles | speedup |
|---|---:|---:|---:|---:|
| baseline | 13.064 | 13.039/13.090 | 1510403 | - |
| gsim | 2.946 | 2.934/2.971 | 1510403 | 0.48x |
| prototype | 6.114 | 6.091/6.140 | 1510403 | 1.00x |

- speedup vs Verilator: 2.137x
- speedup vs GSIM: 0.482x
- raw A/B: `/home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/isolated/O3/ab`

## Reproduce

```sh
flock /home/abc/gsim-probe/build.lock taskset -c 5 g++ -O3 -std=c++17 -I /home/abc/gsim-sv-proto-p4/out/stage3/base /home/abc/gsim-sv-proto-p4/out/stage3/base/model.cpp /home/abc/gsim-sv-proto-p4/bench/npc_main.cpp -o /home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/O3/npc
flock /home/abc/gsim-probe/build.lock /usr/sbin/python3 /home/abc/gsim-sv-proto-p4/bench/run_ab.py --image /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --baseline '/home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc {image}' --gsim '/home/abc/npc-gsim-bench/npc/build/0650165e4f68385655df3c6d7219a0decd1d10619f74aabcf9276c63cab9b51b/623860e501fffcb05485c6bc8ffe465aafcef5b0e85eea5dd67c04dd426a0b85/gsim {image}' --prototype '/usr/sbin/python3 /home/abc/gsim-sv-proto-p4/bench/stage1.py --rss-exec /home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/isolated/O3/logs/rss.log -- /home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/O3/npc {image}' --runs 3 --cpus 5 --out-dir /home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/isolated/O3/ab --sim-exe verilator=/home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc --sim-exe gsim=/home/abc/npc-gsim-bench/npc/build/0650165e4f68385655df3c6d7219a0decd1d10619f74aabcf9276c63cab9b51b/623860e501fffcb05485c6bc8ffe465aafcef5b0e85eea5dd67c04dd426a0b85/gsim --sim-exe prototype=/home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/O3/npc --model-dir prototype=/home/abc/gsim-sv-proto-p4/out/stage3/base --timeout 300.0
```
