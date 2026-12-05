# MT golden check

- status: **PASS**
- created: 2026-12-05T18:08:09.764032+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- prefix golden: 80 B sha256 `1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274`

## Summary

| T | binary sha256 | .text B | prefix | full | first mismatch |
|---:|---|---:|---|---|---|
| 1 | `1035a951d34af1c2` | 1017687 | PASS | PASS | - |

## T=1

- binary: `/home/abc/gsim-sv-proto-m2/out/mt/npc_t1_clang`

### prefix

- status: **PASS**
- uart: 80 B sha256 `1d40202d17914577`
- cycles: 200000; trap: None; halt pc: None; code: None; exit: 1
- wall: 0.563 s; user: 0.502 s; RSS: 136044 KiB; lock wait: 0.00 s

### full

- status: **PASS**
- uart: 513 B sha256 `0a299bbfbc1b5533`
- cycles: 1510403; trap: good; halt pc: 0x0000000080003aa6; code: 0; exit: 0
- wall: 4.070 s; user: 4.015 s; RSS: 136080 KiB; lock wait: 0.00 s
