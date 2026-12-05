# Stage 3 P4 build config: align32

- status: **PASS**
- created: 2026-12-05T12:58:33.087771+00:00
- kind: plain
- flags: `-O3 -std=c++17 -falign-functions=32`
- model: `/home/abc/gsim-sv-proto-p4/out/stage3/base` (8365868 source bytes, 1 cpp / 1 h)
- binary: `/home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/align32/npc` (1480088 B, sha256 a6068ef84d6a91a2)
- .text: 1411151 B
- compiler: g++ -- g++ (GCC) 16.2.1 20260810

## Compile

| step | wall s | user s | sys s | exit | log |
|---|---:|---:|---:|---:|---|
| compile | 60.048 | 58.840 | 1.070 | 0 | `/home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/align32/logs/compile.log` |

Compile CPU total: 59.910 s

## 200k prefix

- status: **PASS**
- bytes: 80 / 80 golden
- sha256: 1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274
- expected: 1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274
- first mismatch: None
- wall: 61.957 s (informational)

## Full-image A/B

- rounds: 1 (interleaved, `taskset -c 2`, same image)
- checks passed: True
- isolation: uncontended screen run
- max RSS: 136404 KiB

| simulator | wall median s | wall min/max s | cycles | speedup |
|---|---:|---:|---:|---:|
| baseline | 13.153 | 13.153/13.153 | 1510403 | - |
| gsim | 2.993 | 2.993/2.993 | 1510403 | 0.49x |
| prototype | 6.171 | 6.171/6.171 | 1510403 | 1.00x |

- speedup vs Verilator: 2.131x
- speedup vs GSIM: 0.485x
- raw A/B: `/home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/align32/ab`

## Reproduce

```sh
flock /home/abc/gsim-probe/build.lock g++ -O3 -std=c++17 -falign-functions=32 -I /home/abc/gsim-sv-proto-p4/out/stage3/base /home/abc/gsim-sv-proto-p4/out/stage3/base/model.cpp /home/abc/gsim-sv-proto-p4/bench/npc_main.cpp -o /home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/align32/npc
flock /home/abc/gsim-probe/build.lock /usr/sbin/python3 /home/abc/gsim-sv-proto-p4/bench/run_ab.py --image /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin --baseline '/home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc {image}' --gsim '/home/abc/npc-gsim-bench/npc/build/0650165e4f68385655df3c6d7219a0decd1d10619f74aabcf9276c63cab9b51b/623860e501fffcb05485c6bc8ffe465aafcef5b0e85eea5dd67c04dd426a0b85/gsim {image}' --prototype '/usr/sbin/python3 /home/abc/gsim-sv-proto-p4/bench/stage1.py --rss-exec /home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/align32/logs/rss.log -- /home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/align32/npc {image}' --runs 1 --cpus 2 --out-dir /home/abc/gsim-sv-proto-p4/bench/results/stage3/p4/screen-plain/align32/ab --sim-exe verilator=/home/abc/ysyx-workbench/npc/build/2390146dbcae3f23617931c5a8489f5555c2a382b1572a5efdd1aad59ff86969/0fc5d1b93d3c840088647a593c4db0ccac37e79a8723a681f97bb5a8d674e991/ysyx_26030103_npc --sim-exe gsim=/home/abc/npc-gsim-bench/npc/build/0650165e4f68385655df3c6d7219a0decd1d10619f74aabcf9276c63cab9b51b/623860e501fffcb05485c6bc8ffe465aafcef5b0e85eea5dd67c04dd426a0b85/gsim --sim-exe prototype=/home/abc/gsim-sv-proto-p4/out/stage3/build_matrix/align32/npc --model-dir prototype=/home/abc/gsim-sv-proto-p4/out/stage3/base --timeout 300.0
```
