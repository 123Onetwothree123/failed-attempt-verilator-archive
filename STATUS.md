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

## Session map

G1 `ses_dbaecb370ffeIV9Erv01nN0CwH` (`g1-graph`),
G2 `ses_dbaec8d3fffeqYgjewC5YnTP1O` (`g2-exec`),
G3 `ses_dbaec6cb9ffeppRtvUG2FkQ6d7` (`g3-bench`),
G4 `ses_dbaec4bceffe3tYB3i11916nee` (`g4-semantics`).
