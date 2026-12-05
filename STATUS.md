<<<<<<< HEAD
<<<<<<< HEAD
# Integration status (lead)

Updated: 2026-12-05.

## Integrated

- G3: `bench/run_one.py`, `bench/run_ab.py`, baseline results. Verilator
  median ~13.33 s, GSIM median ~3.01 s on the current image; cycles
  1,510,403; UART/halt identical. Historical 12.72/2.53/1,744,054 not
  reproducible with the present image. See `STATUS-G3.md`.
- G4: `docs/SUBSET.md`, `docs/CORRECTNESS.md`, `tests/sv/`, `tests/diff/`.
  Fixture-mode difftest 8/8 and mutation selftest 8/8 pass. See
  `STATUS-G4.md`.

## M2/M3: complete

- G2 @ `2a59f2e` merged (`4319eaf`): wide values via `__int128`/`GsimWide`;
  `tests/run_all.py` 13/13.
- M2 correctness PASS (UART/checksum/PC/cycles exact).
- M3 prototype 24.844 s vs Verilator 13.911 s / GSIM 3.161 s -> **0.56x**,
  below the 1.2x stop threshold. Decision: stop, do not integrate.
- Details: `M2-M3-REPORT.md`; raw A/B in `bench/results/ab-proto/`.

## G1 integrated (14a0f96 -> de81084)

- G1 extractor/validator/synthetic suite merged.
- `python3 ir/tests/run_tests.py` on main: 11/11 PASS, including
  `blocking_nba` and `wide`.
- Full G1+G2+G4 integrated path on main:
  `run_diff.py` with `G4_G1_EXTRACTOR`/`G4_G2_PKG` -> 13/13 PASS at cap 35
  and 13/13 PASS at cap 1 (off/on integrated).
- `check_unsupported.py` -> 5/5 PASS (async reset, dynamic lvalue, latch,
  negedge, timing).
- NPC IR remains 163,621 ops / 0 unsupported; M2-pruned 137,836 ops /
  0 unsupported / 0 host side effects.

## NPC IR status (G1 output present)

- `/home/abc/gsim-sv-proto-g1/out/npc.ir.json` (15:43): 163,621 ops,
  25,278 vars, 2,752 regs, 6 mems, max width 1017, 0 unsupported.
  `ir/validate.py` -> `IR-OK`.
- Lead prune to `bench/keep_min.txt`: `out/m2/npc.ir.json` 137,837 ops,
  24,063 vars, 0 unsupported; all kept top-output drivers present
  (`trap_valid`, `trap_pc*`, `uart_tx*`, `debug_gpr_rdata*`,
  `debug_commit`, `debug_instructions`).
- G2 codegen currently emits a constructor abort for ~500 wide ops; a stub
  model compiles in 65 s / 2.1 MB but is not the M2 target.

## M1/P0 (integrated)

- G4 @ `7e5dadd` merged (`954bd01`): `run_diff.py --no-g1-g2` 13/13 PASS,
  `check_npc.py --self-test` PASS. G4 NPC checker still matches G3's
  Verilator/GSIM logs.
- fwrite-enable decision: v1 side-effect ops have no `enable`; NPC host
  `$fwrite` is dropped (`--drop-side-effects`) and UART is compared via the
  `uart_tx_valid`/`uart_tx_data` pins. Documented in `docs/IR.md` section 7.

## M1 (integrated)

- `g2-exec` @ `e34b165` merged into master @ `59da0b2`.
- `python3 tests/run_all.py` on main: `RESULT PASS failures=0 fixtures=8`,
  including off/on cap 1 vs 35 and the dormant activity cases.
- G4 fixture-mode difftest: 8/8 pass; G4 NPC checker matches the
  Verilator-vs-GSIM baseline logs.

## Integration risks / current blockers

- G2's codegen currently aborts on any value wider than 64 bits. The NPC graph
  has ~571 wide ops (max 1017 bits), including the 128-bit MDU product, 65-bit
  DIV remainder/divisor, 1017-bit MDU instruction queues, and 71/138-bit queue
  memories. This is the M2 blocker and needs a G2-side wide path (cpp_int or
  lane lowering); the lead copy's experimental wide patch is not a deliverable.
- G1's earlier NPC run had 22k unsupported ops, mostly missing child output-pin
  drivers. It is being fixed; verify `bench/check_npc_ir.py` reports zero
  unsupported before M2.
- G3/G4 are integrated and green on fixtures; G4's checker already validates
  the Verilator-vs-GSIM baseline logs (`MATCH`).

## Session map

G1 `ses_dbaecb370ffeIV9Erv01nN0CwH` (`g1-graph`),
G2 `ses_dbaec8d3fffeqYgjewC5YnTP1O` (`g2-exec`),
G3 `ses_dbaec6cb9ffeppRtvUG2FkQ6d7` (`g3-bench`),
G4 `ses_dbaec4bceffe3tYB3i11916nee` (`g4-semantics`).
=======
# G2 status: execution model / codegen

Updated: 2026-12-05 (wide support round)
Branch: `g2-exec` (worktree `/home/abc/gsim-sv-proto-g2`)
Base: `e34b165` (M1) + this round's commit

## Done this round

- Wide values in `interp.py` (oracle) and `codegen.py`:
  - <= 64 bit: `uint64_t` path unchanged.
  - 65..128 bit: `unsigned __int128` (`gs_u128`), with `__int128` signed
    compare/div/rem and arithmetic shift.
  - > 128 bit: fixed-lane `GsimWide { uint64_t l[GSIM_LANES] }`, where
    `GSIM_LANES = ceil(max_width/64)` for the design (16 for the 1017-bit NPC
    queue; 3 for 129..192-bit designs). Add/sub/and/or/xor/not/neg/mul,
    shl/shr/sar (including wide shift counts), unsigned/signed div/rem,
    compare/eq, mux, concat, slice, sext/zext, replicate, reductions,
    reg_next, memory read/write are implemented.
  - Every result is masked to its IR width. Signed compare/div/rem sign-extend
    from the operand width. Shifts of at least the width return 0, or the sign
    fill for `sar`, matching the interpreter.
  - All op classes seen in the NPC IR are covered; `unsupported` still aborts.
- Wide top ports: width > 64 uses `std::array<uint64_t, GSIM_LANES>` accessors.
  Added `gsim_port_lane_count` / `gsim_port_get_lane` / `gsim_port_set_lanes`
  and kept low-word `gsim_port_get` / `gsim_port_set` for the G4 trace driver.
- `fwrite` now honours G1's optional `enable` op (buffer is gated; commit emits
  only while the buffered enable is set). `display` remains always-on.
- G4 robustness bug fixed: an op that consumes an `unsupported` value no longer
  raises a Python `KeyError` from `read()`. Codegen emits a zero literal for
  that edge and the constructor aborts with the original G1 reason.
- New fixtures: `wide_65`, `wide_71`, `wide_128`, `wide_129`, `wide_1017`
  (add/sub/bitwise/not/neg/mul/shift/sar/mux/concat/slice/signed-lt/eq/redxor/
  zext/sext/replicate/reg/mem/const, off and on), plus
  `tests/unsupported_ref.ir.json` for the consumed-unsupported case.
- `docs/CODEGEN.md` updated for the wide ABI and limitations.

## Test results

- `python3 tests/run_all.py` -> `RESULT PASS failures=0 fixtures=13`
  (off cap 1 vs on cap 35 against `interp.py`, dormant profile run,
  both unsupported cases).
- G4 fixture-only: `python3 tests/diff/run_diff.py --no-g1-g2` -> 13/13.
- G4 full G1->G2->trace: `python3 tests/diff/run_diff.py` with
  `G4_G2_PKG=/home/abc/gsim-sv-proto-g2` -> `PASSED 13/13 cases`.
  (Run without an outer `flock`, per G4's README.)
- Generated wide fixtures compile with `g++ -O3 -std=c++17`.

## NPC IR codegen

Target: `/home/abc/gsim-sv-proto/out/npc.ir.json` (current final, 0 unsupported).

| metric | value |
|---|---|
| ops / vars | 163,621 / 25,278 |
| wide ops (>64) | 515 |
| ops >128 | 217 |
| max width | 1017 |
| groups (cap 35) | 5168 (avg 31.54, max 35, cut 0) |
| codegen wall / RSS | 2.23 s / ~305 MB |
| model.cpp / model.h | 15.27 MB / 180 KB |
| compile -O2 (object) | 72.2 s, ~1.72 GB RSS |
| compile -O3 (object) | 77.9 s, ~1.72 GB RSS |
| link with `bench/npc_main.cpp` | 0.68 s, exe 2.92 MB |

`/home/abc/gsim-sv-proto/out/npc_g1_check.ir.json` (unpruned check IR):
- codegen succeeds in 2.31 s (no Python traceback on consumed unsupported),
  model.cpp 16.44 MB.
- **114 unsupported ops remain** in that file (not 1007), all from G1's set;
  the constructor would abort with those reasons. The final `npc.ir.json` and
  `npc_g1_min_fixed.ir.json` have 0 unsupported.

## Remaining / blockers

- NPC functional correctness (M2) is not yet established. A 20,000-cycle smoke
  run of the linked prototype timed out before halt (expected for the 1.5 M
  cycle microbench) and its early UART bytes are not yet validated against the
  Verilator baseline. This needs the G4 `check_npc.py` run over a full image;
  it is not a width-support blocker.
- Wide performance is correctness-first: `GsimWide` always uses the global
  lane count, so 65-bit values in a 1017-bit design pay 16-lane operations.
  Specialize per-width or per-op if `proto-off`/`proto-35` measurements show it
  matters.
- `fwrite`/`display` format args and memory addresses wider than 64 bits are
  rejected at construction (G1 currently emits only `%c` with 8-bit args).

## Done flag

- Wide support: yes (65/71/128/129/1017 fixtures off/on pass).
- G4 consumed-unsupported robustness: yes.
- NPC IR generation/compile report: yes.
- M1: yes.
<<<<<<< HEAD
- M2 (NPC): no, blocked on G1 IR.
>>>>>>> g2-exec
=======
# G1 status -- graph extractor / IR

Branch: `g1-graph`. Worktree: `/home/abc/gsim-sv-proto-g1`.
State: **done** for the Stage 0 deliverables. NPC IR has zero unsupported ops,
the G4 differential suite passes 13/13, and the G4 unsupported suite passes
5/5.

## Deliverables

- `ir/extract.py` -- Verilator `--json-only` netlist -> `gsim-sv-ir` v1.
- `ir/validate.py` -- strict validator for the invariants in `docs/IR.md`.
- `ir/tests/sv/` + `ir/tests/cases/` + `ir/tests/run_tests.py` -- 11 synthetic
  SV cases, each extracted, validated, executed by a small IR interpreter, and
  compared with Icarus Verilog on the same deterministic trace.
- `out/npc.ir.json` -- full NPC graph.
- `out/npc.stats.json` -- counts, histogram, wall time, RSS, JSON size.

## Final NPC extraction

```sh
cd /home/abc/gsim-sv-proto-g1
python3 ir/extract.py ir/tmp/obj/Vriscv32e_npc_SimTop.tree.json \
  --top riscv32e_npc_SimTop --out out/npc.ir.json --stats-out out/npc.stats.json
python3 ir/validate.py out/npc.ir.json
```

Output: `IR-OK out/npc.ir.json: 25278 vars, 163621 ops, 22510 drivers`.

| metric | value |
|---|---|
| design | `riscv32e_npc_SimTop` |
| vars | 25,278 |
| inputs / outputs | 10 / 179 |
| regs / memories | 2,752 / 6 |
| drivers | 22,510 |
| ops | 163,621 |
| max width | 1,017 |
| unsupported | 0 |
| extraction wall | 2.40 s |
| peak RSS | 394 MB |
| `out/npc.ir.json` | 19,483,236 bytes |
| IR sha256 | `cde34f9ce322e6f3f4bd96a00ef7b71bc3b1a4a62f8a8f997278f14478fa4463`; deterministic across runs |

Op histogram:

```json
{"add":8500,"and":9311,"concat":1319,"const":615,"eq":19303,"fwrite":1,
 "ge":195,"gt":146,"le":7,"lt":312,"mem_read":7,"mem_write":6,"mul":17,
 "mux":54922,"ne":80,"neg":6,"not":7694,"or":5584,"redand":1669,
 "redor":1373,"reg_next":2752,"replicate":110,"sar":30,"shl":252,"shr":289,
 "slice":33211,"sub":555,"var":2758,"xor":39,"zext":12558}
```

The 6 memories are 1 x `16777216x64` plus five small Chisel RAMs; 7 reads and
6 writes match their port counts (the large memory has two read ports).

## Synthetic suite

```sh
cd /home/abc/gsim-sv-proto-g1
python3 ir/tests/run_tests.py
```

`11/11 passed`: `add_mux`, `reg_reset`, `concat_slice`, `signed_arith`,
`shifts`, `mem_rw`, `case_casez`, `wide` (97-bit), `hier_multi`
(two child instances), `blocking_nba` (NBA old-value rule),
`comb_temps` (blocking temp read/write chains). The runner uses Icarus
Verilog as an independent oracle; no `flock` is taken around it.

## G4 integration checks

G4 worktree at `g4-semantics` (9cf49be/7e5dadd). G2 was taken from the clean
commit `e34b165` via `git archive` into `/tmp/opencode/g2-e34b165`; the G2
worktree itself has uncommitted local changes that were not used.

Unsupported subset:

```sh
cd /home/abc/gsim-sv-proto-g4
python3 tests/diff/check_unsupported.py \
  --extractor /home/abc/gsim-sv-proto-g1/ir/extract.py
```

`PASSED 5/5`: `async-reset`, `dynamic-lvalue`, `latch`, `negedge-clock`,
`timing`.

Differential suite (run_diff takes its own build lock; do not wrap it):

```sh
cd /home/abc/gsim-sv-proto-g4
G4_G1_CMD='python3 tests/diff/g1_extract.py --sv {sv} --ir {ir} --top {top}' \
G4_G2_CMD='python3 tests/diff/g2_build.py --pkg /tmp/opencode/g2-e34b165 \
  --ir {ir} --out {work}/g2 --model {model} --compare {compare}' \
python3 tests/diff/run_diff.py
```

`PASSED 13/13`: `always_star`, `arith_signed`, `blocking_nba`,
`casez_priority`, `comb_multiwrite`, `concat_slice`, `dormant_branch`,
`if_case`, `mem_rw`, `pipeline`, `reset_mux`, `sext_mixed`, `unary_reduce`.

Cross-check on the final NPC IR with the G2 reference interpreter and
partitioner (clean `e34b165`): loads in 0.44 s, 2 reset steps run, partition is
5,168 groups, average 31.54 ops, max 35, zero cut edges.

## Fixes relevant to the G4 findings

- Union-find aliasing: drivers/reg_nexts are built and stored per canonical
  variable, so child port aliases no longer report `no driver`.
- Block-local automatic variables (`INITIALAUTOMATICSTMT`, `declsp`) are
  collected per block with unique names; `CRESET` reads as 0. This fixes
  `blocking_nba`'s `unresolved varref t`.
- A VAR is state only if it has an `ASSIGNDLY` target; combinational temporaries
  are SSA wires. Blocking reads consult the in-block value map.
- Every non-continuous block is visited once, so pure memory-write blocks and
  side effects are not dropped.
- Dynamic RHS part-selects keep the full source base (`shr` then `slice`).
- `case`/`casez` item priority is source order; the default is the fallback,
  not an outermost mux. `casez` wildcard masks are applied at full width.
- Unsupported cases now emit specific reasons: `async-reset`,
  `negedge-clock`, `timing` (source scan of always-block files), `latch`
  (definite-assignment analysis of `always_comb`/`always @*`), and
  `dynamic-lvalue` for non-constant lvalue part-selects.

## Known gap / interface note

`fwrite` in IR v1 has no enable field. The NPC UART `$fwrite` is guarded by
`io_wrValid`-style logic inside `UART16550_Verification`; the frozen schema
cannot express that guard, so `out/npc.ir.json` emits the required
`fwrite(fd=2, "%c")` unconditionally. The NPC harness contract reads UART from
top-level `uart_tx_valid`, not from `$fwrite`, so this is not on the A/B
correctness path. If the lead wants side-effect fidelity, add an optional
`enable` op id to `fwrite` in IR v2; the extractor already has the guard
condition available in the source AST.

`timing` detection reads the design source files named by the `.tree.meta.json`.
For a bare `.tree.json` with no meta/source files, timing cannot be detected
from the `--no-timing` JSON because Verilator removes the delay node.

`ir/tmp/` still contains the handoff-generated 47 MB netlists plus the
`--json-flat` experiment; they are unchanged and were used as the extraction
input.
>>>>>>> g1-graph
=======
- M2 (NPC functional): no, open.
>>>>>>> g2-exec
