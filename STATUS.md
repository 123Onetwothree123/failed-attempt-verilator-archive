# Integration status (lead)

Updated: 2026-12-05 (Stage 1 start).

## Stage 0 (frozen)

- M2 correctness PASS: UART 513 B, checksum `201d82f4a3363350`, halt PC
  `0x80003aa6`, 1,510,403 cycles; G4 checker MATCH.
- M3 A/B: Verilator 13.911 s, GSIM 3.161 s, prototype 24.844 s -> **0.56x**.
- Profile: 4,698 groups, 437 active/cycle, 12,690 ops/cycle, 926 groups
  checked/cycle; `.text` 2.07 MB; model source 12.44 MB.
- Decision: stop, preserve branches/artifacts as evidence.
- Details: `M2-M3-REPORT.md`, `bench/results/ab-proto/`.

## Stage 1 (active)

Program and metric definitions: `STAGE1-PROGRAM.md`.

Corrected diagnosis from the census of `out/m2/npc.ir.json`:

- GSIM's 10,246 "nodes" are materialized values; our 137,836 "ops" are
  primitive operations. Our comparable materialized count is **15,510**
  (12,762 pure multi-use values + 2,707 regs + 6 mems + 10 inputs + 11
  outputs + 14 sinks), not 13x GSIM's.
- Only 7 ops are dead, so DCE alone is not the lever. The graph is a forest of
  wire expression trees: 21,329 wire vars, 21,336 ops with `dst`.
- The real costs: 67,650 real cross-group edges (the DP reports 0 due to a
  cost bug), per-op materialization in codegen, a 2,707-register full commit
  scan every cycle, 8-bit active-word branch chains, and global 16-lane wide
  values.
- Gate 1 is therefore measured as M < 20k (after fusion), C reduced >=2x, and
  A <= 6,000 then <= 3,000 ops/cycle. F (flat ops) is reported per pass.
- Gate 2 unchanged: full NPC >2x Verilator with bit-identical results.

Shared skeleton on `master` @ `9bc619f`: `gen/opt/util.py`,
`gen/opt/pipeline.py`, `gen/opt/census.py`, `gen/opt/run_opt.py`.

## Stage 1 session map

| Workstream | Session | Worktree | Branch | Owns |
|---|---|---|---|---|
| N1 IR reduction | `ses_dbab01e6bffeVey7XHkIdlXfct` | `/home/abc/gsim-sv-proto-n1` | `n1-reduce` | `gen/opt/{simplify,cse,dce,alias}.py`, census |
| N2 expressions/bits | `ses_dbaae78c1ffeAXyK0cJ8x4V0Ro` | `/home/abc/gsim-sv-proto-n2` | `n2-expr` | `gen/opt/{patterns,bits,cost}.py` |
| N3 codegen/runtime | `ses_dbaae7625ffejRytIpJUO4lrmO` | `/home/abc/gsim-sv-proto-n3` | `n3-codegen` | `gen/group.py`, `gen/codegen.py`, `gen/rt/` |
| N4 bench/correctness | `ses_dbab02c4cffe4AhMa5CD6o2esf` | `/home/abc/gsim-sv-proto-n4` | `n4-bench` | `bench/stage1*.py`, results |

Workers write their own `STATUS.md`; the lead merges in order N1 -> N2 -> N3
and runs the final integrated correctness + 3-round A/B via N4's harness.

## Stage 0 history (condensed)

- G1 merged @ `14a0f96` -> `de81084`; synthetic suite 11/11, diff 13/13,
  unsupported 5/5. IR: 163,621 ops / 0 unsupported; M2 pruned 137,836 ops.
- G2 wide support merged @ `2a59f2e` -> `4319eaf`; `tests/run_all.py` 13/13.
- G3 baseline/A-B runner and GSIM build; G4 subset/difftest/NPC checker.
- `fwrite` enable remains a v1 limitation: NPC host print is dropped and UART
  is compared from the `uart_tx_valid`/`uart_tx_data` pins.
