# Stage 1 result: stage0-base

- status: **PASS**
- created: 2026-12-05T08:43:05.756059+00:00
- ir: `/home/abc/gsim-sv-proto-n4/out/stage0.ir.json` (F=137836, M=15510, C=67650, groups=4698, cap=35)
- wall: 24.171426929002337 s  (13.911 s Verilator -> 0.58x)
- cycles: 1510403
- uart: 513 B, sha256 0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e
- uart checksum: 201d82f4a3363350
- halt: pc 0x0000000080003aa6, code 0
- model source: 12439164 B; .text: 2071721 B; max RSS: 137188 KiB
- A: 12689.84287306103 ops/cycle; G: 926.5599260594689 checked / 437.0013122325631 active per cycle

| sim | wall s | speedup | cycles | uart sha | A | C | M | text B | status |
|---|---|---|---|---|---|---|---|---|---|
| prototype | 24.171 | 0.58x | 1510403 | 0a299bbfbc1b5533 | 12690 | 67650 | 15510 | 2071721 | PASS |
