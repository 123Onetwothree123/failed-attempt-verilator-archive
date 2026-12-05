# MT golden check

- status: **PASS**
- created: 2026-12-05T17:54:10.815387+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- prefix golden: 80 B sha256 `1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274`

## Summary

| T | binary sha256 | .text B | prefix | full | first mismatch |
|---:|---|---:|---|---|---|
| 1 | `b5bf25fdeefe92b5` | 1017687 | PASS | PASS | - |

## T=1

- binary: `/home/abc/gsim-sv-proto-m3/out/mt/npc_t1`

### prefix

- status: **PASS**
- uart: 80 B sha256 `1d40202d17914577`
- cycles: 200000; trap: None; halt pc: None; code: None; exit: 1
- wall: 0.563 s; user: 0.503 s; RSS: 136020 KiB; lock wait: 0.01 s

### full

- status: **PASS**
- uart: 513 B sha256 `0a299bbfbc1b5533`
- cycles: 1510403; trap: good; halt pc: 0x0000000080003aa6; code: 0; exit: 0
- wall: 3.902 s; user: 3.840 s; RSS: 135848 KiB; lock wait: 0.00 s
