# Stage 1 result: candidate-3round

- status: **PASS**
- created: 2026-12-05T10:03:45.041751+00:00
- ir: `/home/abc/gsim-sv-proto/out/stage1/npc-n1.ir.json` (F=98475, M=16672, C=47592, groups=3580, cap=35)
- wall: 20.45993717500096 s  (13.059 s Verilator -> 0.64x)
- cycles: 1510403
- uart: 513 B, sha256 0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e
- uart checksum: 201d82f4a3363350
- halt: pc 0x0000000080003aa6, code 0
- model source: 9192280 B; .text: 1557096 B; max RSS: 136848 KiB
- A: 10189.399264964384 ops/cycle; G: 761.5729073631342 checked / 365.88392038416237 active per cycle

| sim | wall s | speedup | cycles | uart sha | A | C | M | text B | status |
|---|---|---|---|---|---|---|---|---|---|
| prototype | 20.460 | 0.64x | 1510403 | 0a299bbfbc1b5533 | 10189 | 47592 | 16672 | 1557096 | PASS |
