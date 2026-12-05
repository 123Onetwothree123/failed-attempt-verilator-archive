# Integration status (lead)

Updated: 2026-12-05 (Stage 1 checkpoint).

## Stage 0 (frozen)

Correctness PASS; A/B 0.56-0.58x. Details: `M2-M3-REPORT.md`,
`bench/results/ab-proto/`.

## Stage 1 (active)

Program and metrics: `STAGE1-PROGRAM.md`. Full report: `STAGE1-REPORT.md`.

### Candidate (committed)

- IR: `out/stage1/npc-n1.ir.json` = N1 pipeline on the Stage 0 M2 IR
  (`fold,simplify,cse,alias,dce`): **98,475 ops** (from 137,836), 23,013 vars,
  C 47,592 with N3 grouping, wide >64 280.
- Codegen: Stage 0 `gen/codegen.py` + N3 `gen/group.py` (topological DP/refine,
  real cut cost). Commit `b33d50d`.
- Full NPC, N4 harness, 1 run: **20.128 s**, 0.69x vs Verilator 13.911 s,
  UART 513 B sha `0a299bbf...`, checksum `201d82f4a3363350`, halt
  `0x80003aa6`, 1,510,403 cycles. A=10,189 ops/cycle, G=762/366,
  `.text` 1,557,096 B, model 9.19 MB, RSS 136.7 MB.
- Baseline on the same harness: 24.171 s -> candidate is 1.20x faster than
  Stage 0; still 0.69x of Verilator.
- Artifacts: `bench/results/stage1/lead-n1-groupn3/`.

### Negative / not integrated

- N2 `bits`: width narrowing composes to a model that does not boot
  (0 UART at 2M cycles). Not accepted; N2 is bisecting. `patterns` alone is
  near-neutral on N1's IR (<100 ops) and unvalidated on the full NPC.
- N3 `375e0c1` codegen (64-bit/ctz, dirty commit, fusion, per-value lanes):
  root cause of the dead model was `active_.fill(0xFF)` initializing only 8 of
  64 bits; fixed in `34606e6`. Fusion/nofuse full measurements are pending.
  Stage 0 codegen + N3 grouping is the current candidate.
- N3 switch-chain code is uncommitted/experimental; not integrated.

### Gate assessment

- Gate 1: flat F 98,475 (not <20k); materialized M 16,672 (<20k). The original
  "<20k flat ops" target mixed GSIM nodes with primitive ops; see
  `STAGE1-REPORT.md` section 2.1.
- Gate 2: not met (0.69x vs >2x). Stop criterion (<1.2x) applies unless the
  fixed fusion codegen produces a validated step change.

## Session map

| Workstream | Session | Worktree | Branch |
|---|---|---|---|
| N1 IR reduction | `ses_dbab01e6bffeVey7XHkIdlXfct` | `/home/abc/gsim-sv-proto-n1` | `n1-reduce` |
| N2 expressions/bits | `ses_dbaae78c1ffeAXyK0cJ8x4V0Ro` | `/home/abc/gsim-sv-proto-n2` | `n2-expr` |
| N3 codegen/runtime | `ses_dbaae7625ffejRytIpJUO4lrmO` | `/home/abc/gsim-sv-proto-n3` | `n3-codegen` |
| N4 bench/correctness | `ses_dbab02c4cffe4AhMa5CD6o2esf` | `/home/abc/gsim-sv-proto-n4` | `n4-bench` |

N1 and N4 are complete. N2 is debugging the bits pass; N3 is measuring the
fixed fusion codegen. The lead integrates and owns the final A/B.

## Operational incidents

- Two wrong-IR `run_synth`/NPC runs hung at 100% CPU holding the shared build
  lock (N1 slice bug, N3 codegen active-init bug). Both were terminated;
  workers now use bounded `timeout` and 2M-cycle checks. `bench/stage1.py`
  defaults to a 300 s prototype timeout and kills the process tree.

## Stage 0 history (condensed)

G1 11/11 synthetic + 13/13 diff, G2 wide support 13/13, G3 baseline/GSIM A/B,
G4 subset/difftest/NPC checker. `fwrite` enable remains a v1 limitation; NPC
UART is compared from the pin stream.
