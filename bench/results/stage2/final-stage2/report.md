# Stage 2 aggregate: stage2-final

- status: **PASS**
- created: 2026-12-05T11:54:26.640605+00:00
- input: `/home/abc/gsim-sv-proto-s2lead/out/eir/npc.eir.json` (eir)
- codegen: `gen.eir.codegen`
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin`

| mode | status | wall s | cycles | uart B | uart sha256 | checksum | halt pc | halt code | F | M | C | A | G checked | .text B | model src B | RSS KiB |
|---|---|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| prefix | PASS | 0.856 | 200000 | 80 | 1d40202d17914577 | 230ece591ef86f64 | - | - | 126536 | 9324 | 23092 | 23065 | 186 | 1410415 | 8365868 | 136332 |
| full | PASS | 5.924 | 1510403 | 513 | 0a299bbfbc1b5533 | 201d82f4a3363350 | 0x0000000080003aa6 | 0 | 126536 | 9324 | 23092 | 25082 | 195 | 1410415 | 8365868 | 136436 |
