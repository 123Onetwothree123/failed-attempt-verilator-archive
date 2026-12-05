# Stage 3 P4 build config: x86v3

- status: **PASS**
- created: 2026-12-05T12:43:29.170184+00:00
- kind: plain
- flags: `-O3 -std=c++17 -march=x86-64-v3`
- model: `/home/abc/gsim-sv-proto-p4/out/stage3/base` (8365868 source bytes, 1 cpp / 1 h)
- binary: `/home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/x86v3/npc` (1480088 B, sha256 f6345499e5386153)
- .text: 1411119 B
- compiler: g++ -- g++ (GCC) 16.2.1 20260810
- note: needs AVX2/BMI2 (2013+); not the portable default

## Compile

| step | wall s | user s | sys s | exit | log |
|---|---:|---:|---:|---:|---|
| compile | 75.583 | 69.099 | 5.730 | 0 | `/home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/x86v3/logs/compile.log` |

Compile CPU total: 74.829 s

## 200k prefix

- status: **PASS**
- bytes: 80 / 80 golden
- sha256: 1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274
- expected: 1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274
- first mismatch: None
- wall: 2.572 s (informational)

## Full-image A/B

- rounds: 1 (interleaved, `taskset -c 2`, same image)
- checks passed: True
- isolation: CONTENDED screen run (ratios only)
- max RSS: 136468 KiB

| simulator | wall median s | wall min/max s | cycles | speedup |
|---|---:|---:|---:|---:|
| baseline | 26.575 | 26.575/26.575 | 1510403 | - |
| gsim | 5.873 | 5.873/5.873 | 1510403 | 0.43x |
| prototype | 13.802 | 13.802/13.802 | 1510403 | 1.00x |

- speedup vs Verilator: 1.925x
- speedup vs GSIM: 0.425x
- raw A/B: `/home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/x86v3/ab`

## Reproduce

```sh
flock /home/abc/gsim-probe/build.lock g++ -O3 -std=c++17 -march=x86-64-v3 -I /home/abc/gsim-sv-proto-p4/out/stage3/base /home/abc/gsim-sv-proto-p4/out/stage3/base/model.cpp /home/abc/gsim-sv-proto-p4/bench/npc_main.cpp -o /home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/x86v3/npc
flock /home/abc/gsim-probe/build.lock /usr/sbin/python3 /home/abc/gsim-sv-proto-p4/bench/run_ab.py --image /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --baseline '/home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc {image}' --gsim '/home/abc/npc-gsim-bench/npc/build/0650165e4f68385655df3c6d7219a0decd1d10619f74aabcf9276c63cab9b51b/623860e501fffcb05485c6bc8ffe465aafcef5b0e85eea5dd67c04dd426a0b85/gsim {image}' --prototype '/usr/sbin/python3 /home/abc/gsim-sv-proto-p4/bench/stage1.py --rss-exec /home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/x86v3/logs/rss.log -- /home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/x86v3/npc {image}' --runs 1 --cpus 2 --out-dir /home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/x86v3/ab --sim-exe verilator=/home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc --sim-exe gsim=/home/abc/npc-gsim-bench/npc/build/0650165e4f68385655df3c6d7219a0decd1d10619f74aabcf9276c63cab9b51b/623860e501fffcb05485c6bc8ffe465aafcef5b0e85eea5dd67c04dd426a0b85/gsim --sim-exe prototype=/home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/x86v3/npc --model-dir prototype=/home/abc/gsim-sv-proto-p4/out/stage3/base --timeout 300.0
```
