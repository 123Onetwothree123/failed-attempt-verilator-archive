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

## Pending

- G2: NPC codegen with a wide-value path (>64 bits) and the unsupported
  `read()` KeyError fix.
- Lead: integrated NPC prototype, then A/B.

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

Updated: 2026-12-05
Branch: `g2-exec` (worktree `/home/abc/gsim-sv-proto-g2`)
Base: `6f1383e` (handoff) + this round's commit

## Done

- M1 synthetic off/on differential suite passes.
  - `gen/interp.py`: reference three-phase interpreter (pre-edge settle, commit,
    post-edge settle), persistent per-op `reg_next` / `mem_write` / side-effect
    buffers, arbitrary-width Python integers.
  - `gen/group.py`: op DAG excluding `const`/`unsupported`, hard contraction
    (outdeg=1, indeg=1, same-pred siblings) under the size cap, topological
    order, contiguous-group prefix DP minimizing cut edges, stats/histogram.
  - `gen/codegen.py`: emits `model.h` / `model.cpp` / `stats.json`; 8-bit
    coarse activity words; field-vs-local value placement; change-activated
    successor bits; three-phase `step()`; register/memory/side-effect buffers;
    `unsupported` aborts at construction; optional profile counters.
  - `gen/synth_main.cpp` + `gen/run_synth.py`: deterministic plan driver,
    generated model vs interpreter, side-effect streams included.
  - `docs/CODEGEN.md`: ABI, name mapping, build/flags, stats, limitations.
  - `.gitignore` for `__pycache__`; removed committed bytecode from the index.

## M1 result

Command:

```sh
python3 tests/run_all.py
```

Result: `RESULT PASS failures=0 fixtures=8`.

Every fixture passes against `interp.py` at `--max-supernode 1` (off) and 35
(on), plus the dormant fixture at 1 / 8 / 35 with a 20-cycle input hold and
profile counters, plus the `unsupported` abort test.

| fixture | off groups | on groups | covers |
|---|---|---|---|
| simple | 9 | 1 | lead smoke: mux/add/reg/reset |
| alu | 6 | 1 | add/xor/mux |
| reg_reset | 6 | 1 | reg + sync reset, registered output |
| mem | 7 | 1 | mem write/read, 2 read ports, OOB addr |
| signed | 6 | 1 | signed lt/div/mod, sar |
| bits | 10 | 1 | slice/shifts/concat/zext/sext/replicate |
| dormant | 21 | 1 | gated branch |
| side_effect | 7 | 1 | `%c` display, `%x` fwrite fd2, finish |

Dormant activity evidence (`dormant`, cap 8, 80 cycles, hold 20):
`checked=16 active=16 ops=84` over 160 settles, i.e. the branch supernodes are
inactive on almost every settle.

Semantics notes verified by the suite:

- Outputs sampled after `step()` are post-edge, including side effects.
- `reg_next`/`mem_write`/`fwrite` buffers persist per op and are consumed only
  at commit; post-edge re-evaluation follows commit activation.
- Memory reads see pre-commit contents during the pre-edge settle; a write
  activates all reads of the memory.
- Values are masked to width; activity is `new != old`.

## Build / resources

- Generated C++ compiles with `g++ -O3 -std=c++17` (the suite compiles each
  fixture; `-Wall -Wextra` was also checked).
- All commands were run with `-j2`-scale work only; `free -g` reported
  `available` 15-16 GB throughout. No Verilator/GSIM/NPC build was run, so
  `flock /home/abc/gsim-probe/build.lock` was not needed.

## Blockers

- NPC/M2 cannot start: `/home/abc/gsim-sv-proto-g1/out/npc.ir.json` does not
  exist yet; G1 currently only has `tests/fixtures/simple.ir.json`. No NPC IR
  was forced; waiting for G1 rather than fabricating one.
- Width > 64 is rejected at generation (explicit constructor abort, no silent
  truncation). The interpreter supports arbitrary widths and remains the oracle
  if wide ops show up on NPC live paths.

## Next step

1. When G1 publishes `out/npc.ir.json`: generate, record groups/avg/max/cut,
   generated code size, compile time, and wide-op counts; build the model.
2. M2 harness for the NPC: 20-cycle reset, UART drain via `fwrite`/display,
   sample `trap_valid` / halt PC / GPR a0 after `step()`, compare against the
   Verilator baseline image and cycle count.
3. If NPC IR has a 16M-deep memory, the current `std::vector<uint64_t>` costs
   128 MB per memory; measure and revisit before M3.

## Done flag

- M1: yes.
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
