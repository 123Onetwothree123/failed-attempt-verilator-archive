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

- G1: final commit/STATUS; IR file is present and validates.
- G2: NPC codegen with a wide-value path (>64 bits).
- Lead: integrated NPC prototype, then A/B.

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
