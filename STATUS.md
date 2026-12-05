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

- G1: NPC IR with zero unsupported ops.
- G2: synthetic M1, then NPC codegen.
- Lead: integrated synthetic off/on, then NPC A/B.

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
