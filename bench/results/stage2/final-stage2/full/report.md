# Stage 2 result: stage2-final [full]

- status: **PASS**
- created: 2026-12-05T11:53:15.542135+00:00
- input: `/home/abc/gsim-sv-proto-s2lead/out/eir/npc.eir.json` (eir)
- codegen: `gen.eir.codegen` cap=320 groups=/home/abc/gsim-sv-proto-s2lead/out/eir/npc.groups.g320.json
- wall: 5.924 s
- cycles: 1510403
- uart: 513 B, sha256 0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e
- uart checksum: 201d82f4a3363350
- halt: pc 0x0000000080003aa6, code 0
- IR: F=126536 M=9324 C=23092 groups=518
- A: 25082 ops/cycle; G: 195 checked / 104 active per cycle
- model source: 8365868 B; .text: 1410415 B; max RSS: 136436 KiB

- verilator_wall_s: 12.765
- gsim_wall_s: 2.871
- speedup_vs_verilator: 2.155

### A/B

| simulator | runs | wall median s | wall min/max s | cycles | uart sha256 |
|---|---:|---:|---:|---:|---|
| baseline | 3 | 12.765 | 12.760/12.887 | 1510403 | 0a299bbfbc1b5533 |
| gsim | 3 | 2.871 | 2.864/2.887 | 1510403 | 0a299bbfbc1b5533 |
| prototype | 3 | 5.924 | 5.910/5.935 | 1510403 | 0a299bbfbc1b5533 |
