# MT golden check

- status: **PASS**
- created: 2026-12-05T16:37:53.937066+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- prefix golden: 80 B sha256 `1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274`

## Summary

| T | binary sha256 | .text B | prefix | full | first mismatch |
|---:|---|---:|---|---|---|
| 1 | `55cdbb1bcb2b0185` | 1457185 | PASS | PASS | - |

## T=1

- binary: `/home/abc/gsim-sv-proto-m3/out/mt/npc_t1`

### prefix

- status: **PASS**
- uart: 80 B sha256 `1d40202d17914577`
- cycles: 200000; trap: None; halt pc: None; code: None; exit: 1
- wall: 0.724 s; user: 0.663 s; RSS: 136376 KiB; lock wait: 30.55 s

### full

- status: **PASS**
- uart: 513 B sha256 `0a299bbfbc1b5533`
- cycles: 1510403; trap: good; halt pc: 0x0000000080003aa6; code: 0; exit: 0
- wall: 5.022 s; user: 4.965 s; RSS: 136512 KiB; lock wait: 42.57 s
