# v2 execution plan (interface)

Status: design only.  The EIR file format stays v1 (`docs/EIR.md`).  v2 adds a
*derived* plan artifact; it never changes EIR semantics.

## Why a separate plan

The v1 model binds grouping and execution in `gen/eir/codegen.py`: group
membership, field/local choice, active-word encoding and the settle body are
decided while emitting.  v2 needs to compare execution models (gated vs
ungated, per-word vs sink-only gating, table vs switch case lowering) without
forking the emitter per experiment.  The plan is the comparison unit.

## Artifact

```json
{
  "format": "gsim-sv-v2-plan",
  "version": 1,
  "eir": {"path": "out/eir/npc.eir.json", "sha256": "6da3283d..."},
  "groups": {"path": "out/eir/npc.groups.g192.json", "sha256": "2b112c92..."},
  "exec": {
    "mode": "ungated",
    "active_words": 0,
    "sink_gates": [{"sink": 3, "inputs": [12, 91], "bit": 0}],
    "reg_buffers": [{"class": 0, "count": 2706}, {"class": 1, "count": 1}],
    "group_order": [0, 1, 2],
    "chunk_groups": [8, 8, 8]
  },
  "cases": [
    {"root": 4711, "selector": 2175, "kind": "table",
     "width": 2, "arms": [0, 1, 2, 3], "const": true},
    {"root": 5120, "selector": 2184, "kind": "switch",
     "width": 5, "arms": [0, 1, 2, 3, 4], "const": false}
  ],
  "stats": {"F_before": 126536, "F_after": 0, "M": 0, "fields": 0}
}
```

Fields:

| field | meaning |
|---|---|
| `exec.mode` | `gated` (v1 semantics) or `ungated` (all groups every step) |
| `exec.sink_gates` | side-effect groups that keep an activity bit; `inputs` are the direct EIR node leaves whose change fires them |
| `exec.reg_buffers` | per-width-class current/next register arrays (double buffer) |
| `exec.group_order` | topological group order (must equal the group artifact order) |
| `exec.chunk_groups` | groups per emitted settle function (4 words x 8 groups) |
| `cases` | case-chain lowerings; `kind: "table"` requires all arms const and a dense selector range; otherwise `switch` |
| `stats` | descriptive only, never semantic |

## EIR invariants v2 relies on

- Inputs/regs are the only state; every `comb`/`mem_read` is a pure function of
  current state and inputs (`docs/EIR.md` section 7).
- Groups are topologically ordered; one settle pass is a fixed point (P7
  measured zero leftover activity words).
- A `reg` next-state tree may read any reg (including itself); current values
  must stay stable until commit.
- Sinks are group members.  `mem_write`/`finish` are idempotent under
  re-evaluation (persistent enable buffer); `fwrite`/`display` are not and must
  stay gated.

## Normalization passes (v2 annotations)

1. Extension folding: remove `zext`/`sext` whose consumer width semantics make
   the cast redundant (P13 upper bound -9.8% of F).
2. Case-chain lowering: replace
   `mux(eq(x,c1),a1, mux(eq(x,c2),a2, ...))` with one table/switch dispatch.
   P15 census: 8,188 chains, 55,608 eq+mux ops (43.9% of F), 95.6% all-const;
   dynamic saving ~12-18% of A, concentrated in L=3, L=15 and L=31 chains.
3. Lazy-arm inlining: inline single-use arm-only nodes into the `?:` (P12:
   6.49% of A).
4. Do **not** add predicate sharing: it trades a 2-op recompute for a load plus
   N activation broadcasts; P7 b4f4 measured this at +0.1%.

## Validation contract

Every plan must reproduce, in order: 13 EIR fixtures, 200k prefix UART,
full-image UART/cycles/halt PC, second image.  Any plan that changes a UART
byte is rejected before timing.
