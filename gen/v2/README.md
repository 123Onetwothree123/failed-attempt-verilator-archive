# gen/v2: execution model v2 (design skeleton, not implemented)

Status: interface skeleton for the P15 design (`V2-DESIGN.md`).  Nothing in this
directory is on the default path; `gen/eir/*` and the release build are
unchanged.

The v1 stack stays the product until a v2 candidate passes the M2/M3 gates in
`V2-DESIGN.md`.  v2 consumes the same EIR and g192 groups and only replaces the
execution plan + C++ emission.

## Files

| file | role |
|---|---|
| `IR.md` | execution-plan artifact schema and the EIR invariants v2 relies on |
| `pipeline.py` | `normalize() -> plan() -> emit()` interfaces (raise NotImplemented) |
| `codegen.py` | CLI entry; refuses to run until the interfaces are implemented |
| `README.md` | this file |

## Boundaries

- Input is immutable: `out/eir/npc.eir.json` (schema v1) and
  `out/eir/npc.groups.g192.json` (format v1).  v2 may add annotations to a
  copy, never change the meaning of an EIR field.
- Output is a `model.h`/`model.cpp` pair with the same `GsimModel` ABI as
  `gen/eir/codegen.py`, so `bench/npc_main.cpp` and the fixture harnesses work
  unchanged.
- The v1 generator keeps its byte-identical default.  v2 is `--v2` opt-in
  until the M4 decision.
- Convergence is bit-identical: 200k prefix UART, full 513-byte UART, 13 EIR
  fixtures, and the second image must match the v1 golden.

## Pipeline

```
EIR + groups
   |  normalize(): extension folding, case-chain tables, lazy-arm inlining
   v
normalized EIR (annotation-compatible)
   |  plan(): exec mode, reg double buffering, sink-only gating, group order
   v
v2 plan JSON
   |  emit(): C++ (model.h/model.cpp)
   v
clang -O3 -std=c++17 [-flto | PGO]  ->  npc
```

`plan()` is where the architecture is chosen per node, not in the emitter:
the emitter only renders a plan.
