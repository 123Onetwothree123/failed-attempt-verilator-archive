# E3 status - EIR optimization + grouping

Worktree: `/home/abc/gsim-sv-proto-s2e3`, branch `e3-opt`.
Updated: 2026-12-05 (checkpoint after Milestone A, before the full NPC run).

## State

- Contract docs copied into this branch: `STAGE2-PROGRAM.md`, `docs/EIR.md`
  (lead revision `3b07a6f`, including `mem_read.var`, input leaves and the
  every-reg commit rule).
- `gen/eir/group.py`: contract-complete grouping artifact. Builds the
  value-dependency DAG over non-input nodes and sinks, hard-contracts
  outdeg=1 / indeg=1 / same-pred siblings under a node and/or op cap,
  topologically orders, runs the prefix DP (cut, check, amplification,
  boundary terms), then boundary refinement. Output is exactly
  `gsim-sv-eir-groups` v1 with `format/version/cap/node_group/sink_group/
  groups/stats`. Input nodes are **not** group members: they are excluded from
  `groups[].nodes` and from size/ops counts; `node_group[input]` is populated
  with its minimum consumer group (or 0) for consumers that index the array.
  Reg and mem_read nodes remain members.
- `gen/eir/opt.py`: first optimizer cut with constant folding, algebraic
  identities, slice/zext/sext/mux canonicalization, node CSE, repeated-subtree
  extraction, single-use inlining, max-expr-ops re-cutting, DCE and
  topological renumbering. `bits` narrowing is not implemented (experimental
  per program).
- `tests/eir_opt/eir_ref.py`: independent contract validator + EIR->v1
  flattener + `gen.interp` trace comparison, so E3 can test before E1's
  artifacts exist.
- `tests/eir_opt/test_group.py`: JSON contract, membership, cut recount,
  topological order, determinism, node/op cap, objectives, report and
  optional E1-artifact tests. All green.
- Hand-made fixtures: `tests/eir_opt/fixtures/simple.eir.json`,
  `optcases.eir.json`.

## Commands

```sh
python3 tests/eir_opt/test_group.py

python3 -m gen.eir.group --eir <eir> --out <groups.json> \
    --cap 35 [--cap-ops 64] [--objective cut|amp]

python3 -m gen.eir.opt --eir <eir> --out <opt.eir.json> \
    [--max-expr-ops 64] [--report <report.json>]
```

## Fixture results (hand-made, flatten equivalence)

| fixture | F_tree | M | M_comb | after F_tree | after M | trace EQ |
|---|---:|---:|---:|---:|---:|---|
| simple.eir.json | 8 | 13 | 4 | 6 | 10 | PASS (2 seeds x 20 cyc) |
| optcases.eir.json | 11 | 12 | 6 | 2 | 8 | PASS (2 seeds x 20 cyc) |

Pass hits on `optcases`: fold, xor(x,x), mux same arms, slice(zext), alias
slice full, mul(x,1), node CSE, inline, DCE.

## E1 NPC EIR (read-only input)

`/home/abc/gsim-sv-proto-s2e1/out/eir/npc.eir.json`:

- M = 9,324 (M_comb 6,601, M_state 2,717, M_sink 6, R 2,707)
- F = 129,256 (F_tree 126,536); tree max 64 ops, depth max 38; avg ~19 ops
- node tree-size buckets: 745 x1, 1,942 x2-4, 2,351 x5-8, 862 x9-16,
  3,076 x17-32, 332 x>x32

### Node-cap sweep (no op cap)

Inputs excluded from groups as required. C is the group artifact's
`cut_edges`; C_state is reported separately.

| cap | groups | C | C_state | max_ops | avg_ops | max_members | wall (Python) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 1,255 | 27,322 | 6,206 | 486 | 103.0 | 8 | 0.58 s |
| 16 | 646 | 25,005 | 5,650 | 734 | 200.1 | 16 | 0.42 s |
| 24 | 452 | 23,199 | 5,320 | 903 | 286.0 | 24 | 0.53 s |
| 35 | 305 | 21,584 | 5,254 | 1,177 | 423.8 | 35 | 0.45 s |
| 48 | 230 | 20,475 | 4,868 | 1,479 | 562.0 | 48 | 0.56 s |

### Node + op-cap sweep

| cap | cap_ops | groups | C | C_state | max_ops | avg_ops | max_members |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 48 | 32 | 4,842 | 30,995 | 8,131 | 64 | 26.7 | 32 |
| 48 | 64 | 2,497 | 28,291 | 7,326 | 64 | 51.8 | 48 |
| 48 | 96 | 1,668 | 26,688 | 6,581 | 96 | 77.5 | 48 |
| 48 | 128 | 1,212 | 25,772 | 6,220 | 128 | 106.7 | 48 |
| 48 | 192 | 784 | 24,562 | 5,728 | 192 | 164.9 | 48 |
| 48 | 256 | 599 | 23,219 | 5,594 | 256 | 215.8 | 48 |
| 35 | 96 | 1,670 | 26,697 | 6,598 | 96 | 77.4 | 35 |
| 35 | 128 | 1,217 | 25,951 | 6,241 | 128 | 106.2 | 35 |
| 24 | 96 | 1,684 | 26,713 | 6,622 | 96 | 76.8 | 24 |

Observations so far: the node cap alone gives small C but very large optrees
per group; a max-ops cap is the useful knob. `cap_ops=64` is comfortably under
the C target with far fewer groups than `cap_ops=32`. Exact A and wall need
E2's codegen/profile; the next step is an EIR activity simulator to rank these
configurations before spending codegen/compile time.

## Equivalence

- Hand-made fixtures: EIR -> v1 flatten -> `gen.interp` traces identical
  before/after every pass (outputs, stdout/stderr, regs, mems), 2 seeds x 20
  cycles.
- E1 fixtures and the NPC EIR: opt/flatten equivalence is the next task.
- E1's own flatten is not imported; `tests/eir_opt/eir_ref.py` is an
  independent implementation of the frozen contract.

## Blockers / caveats

- No E2 codegen yet, so C/A/wall from generated C++ is not available. A-shape
  below is computed from EIR tree sizes; exact A/G will be profiled after E2.
- The current DP amplification term is a coarse `acc_ops * span` proxy. The
  default `objective=cut` keeps its weight at 0 until activity data exists;
  `objective=amp` is wired for a measured comparison.
- Grouping currently includes all six NPC sinks and all reg/mem_read nodes;
  input nodes are excluded per the lead checkpoint.

## Next

1. Run `opt.py` on every E1 fixture and the NPC EIR with independent flatten
   equivalence; reject any semantic change.
2. Add an EIR group-activity simulator (active groups/cycle, evaluated tree
   ops/cycle A) and use it to compare cap/cap-ops rows on a short NPC prefix.
3. Produce `out/eir/npc.opt.eir.json` + `out/eir/npc.groups.json` for E2 and
   report F/M/C before/after plus tree depth/size and A-shape.
4. Tune the DP weights only from the measured activity table.
