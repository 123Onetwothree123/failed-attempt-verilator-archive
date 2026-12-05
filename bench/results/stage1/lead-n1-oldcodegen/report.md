# Stage 1 result: lead-n1-oldcodegen

- status: **PASS**
- created: 2026-12-05T09:21:30.709612+00:00
- ir: `/home/abc/gsim-sv-proto/out/stage1/npc-n1.ir.json` (F=98475, M=16672, C=51786, groups=3368, cap=35)
- wall: 21.724708560999716 s  (13.911 s Verilator -> 0.64x)
- cycles: 1510403
- uart: 513 B, sha256 0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e
- uart checksum: 201d82f4a3363350
- halt: pc 0x0000000080003aa6, code 0
- model source: 9191903 B; .text: 1533304 B; max RSS: 136680 KiB
- A: 10441.912230709288 ops/cycle; G: 730.6646186481356 checked / 359.87740291829397 active per cycle

| sim | wall s | speedup | cycles | uart sha | A | C | M | text B | status |
|---|---|---|---|---|---|---|---|---|---|
| prototype | 21.725 | 0.64x | 1510403 | 0a299bbfbc1b5533 | 10442 | 51786 | 16672 | 1533304 | PASS |
