# MT golden check

- status: **PASS**
- created: 2026-12-05T18:02:07.962310+00:00
- image: `/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin` sha256 `36410da9d61b5a913e50c83902e47eda4e43f7ee0101c29179c9b164e2eb9ea9`
- prefix golden: 80 B sha256 `1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274`

## Summary

| T | binary sha256 | .text B | prefix | full | first mismatch |
|---:|---|---:|---|---|---|
| 2 | `fd1f8f0b3dd8d8b8` | 1320695 | PASS | PASS | - |

## T=2

- binary: `/home/abc/gsim-sv-proto-m2/out/mt/npc_t2_clang`

### prefix

- status: **PASS**
- uart: 80 B sha256 `1d40202d17914577`
- cycles: 200000; trap: None; halt pc: None; code: None; exit: 1
- wall: 1.455 s; user: 2.757 s; RSS: 136612 KiB; lock wait: 270.05 s

### full

- status: **PASS**
- uart: 513 B sha256 `0a299bbfbc1b5533`
- cycles: 1510403; trap: good; halt pc: 0x0000000080003aa6; code: 0; exit: 0
- wall: 10.744 s; user: 21.230 s; RSS: 136332 KiB; lock wait: 9.83 s
