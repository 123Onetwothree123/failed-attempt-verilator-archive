# Stage 3 program: closing the active-work gap

Date: 2026-12-05. Owner: lead. Base: master `793067e` (code freeze `129fcea`,
docs on top). Lead worktree: `/home/abc/gsim-sv-proto-s3lead`, branch
`s3-lead`.

Status: program definition. Stage 2's backend is frozen and validated; Stage 3
changes optimization, grouping, and build only. No changes to the EIR contract
(`docs/EIR.md`) or the model ABI are allowed; the v1 IR stays the reference
semantics.

## 1. Objective and gates

Full NPC `microbench-riscv64gc-npc.bin`: 1,510,403 cycles, UART 513 B sha256
`0a299bbf...`, checksum `201d82f4a3363350`, halt PC `0x80003aa6`, code 0.

| gate | wall | vs Verilator 12.765 s | vs Stage 2 |
|---|---:|---:|---:|
| Stage 2 plain `-O3` | 5.924 s | 2.15x | 1.00x |
| **Gate A (required)** | **<= 4.5 s** | 2.84x | 1.32x |
| **Gate B (target)** | **<= 3.5 s** | 3.65x | 1.69x |
| Stretch | <= 2.9 s | 4.40x | 2.04x |
| GSIM | 2.871 s | 4.45x | 2.06x |

Gate A is judged on the **plain `-O3`** build. PGO results are reported
separately and never substitute for a Gate A pass. Everything must stay
cycle-identical on the full image and byte-identical on the 200k UART prefix.

## 2. Frozen baseline

| metric | value |
|---|---:|
| F (tree op instances) | 126,536 |
| M (nodes + sinks) | 9,324 |
| R (reg nodes) | 2,707 |
| groups / avg ops | 518 / 249.5 |
| nodes per group min/med/max | 1 / 17 / 35 |
| C (group cut edges) | 23,092 |
| A (static ops in active groups) per cycle | 25,082 |
| G checked / active per cycle | 194.7 / 103.7 |
| wall per cycle | 3.922 us |
| implied per-op | 0.156 ns (~0.47 host cycles at 3 GHz) |
| GSIM wall per cycle | 1.900 us |
| `.text` / RSS | 1,410,415 B / 136 MB |
| 200k prefix | 0.856 s |

Artifacts (verified sha256 `6da3283d...` EIR, `c152102b...` groups):
`/home/abc/gsim-sv-proto/out/eir/npc.eir.json`,
`/home/abc/gsim-sv-proto/out/eir/npc.groups.g320.json`. Copy them into each
worktree's `out/eir/`; do not rebuild them per experiment.

## 3. Cost model and what it says

Decomposition of the 3.922 us/cycle:

```
wall/cycle = c_chk * G_checked + c_op * A + c_commit * (regs/mem) + c_field * fields
```

- `c_op * A` = 25,082 x 0.156 ns = 3.91 us. **Op execution is ~99% of the
  measured wall at the current check count.** Check overhead is ~0.06 us
  (195 checks x ~0.3 ns). This is why the g40..g320 curve plateaued: below
  g320 the extra fields/compares and code spread cost more than the extra
  activation precision saves.
- Fusion already pushed per-op to ~0.5 host cycles. There is no meaningful
  per-op headroom left: GCC is already contracting masks/slices/constants
  and CSE-ing cross-statement duplicates. **Stage 3 must reduce A (ops
  executed), not per-op cost.**
- GSIM on the same image runs 2.06x faster with a comparable node count
  (M ~= 10k). It evaluates roughly 5% of nodes per cycle, because every
  materialized node has its own active bit. We evaluate ~20% of all ops per
  cycle because activation granularity is the 320-op group. The gap is
  active-work granularity, not arithmetic cost.

### 3.1 Sub-cone break-even

Group: `n` materialized nodes, `s = 13.5` ops/node, entered with `n_eval`
nodes actually needing evaluation. Gating cost: one bit test per node
(`c_test`) plus one dispatch per evaluated node (`c_disp`). Using
`c_test = 0.3 ns`, `c_disp = 0.4 ns`, `c_op = 0.156 ns`:

| n_eval/n | saved us/cycle (104 entries) | added us/cycle | net wall |
|---:|---:|---:|---:|
| 1/3 | 1.8 | 0.8 | ~3.2 s |
| 2/3 | 0.5 | 0.8 | ~5.4 s |
| 5/6 | 0.13 | 0.8 | no-go |

Decision rule for P2: P1's measured `n_eval/n` distribution must predict
**>= 10% wall** before P2 writes production code; if the prediction is
5-10% P2 prototypes one variant and measures; `< 5%` is a no-go and P2 is
cancelled.

### 3.2 Ruled out (do not retry)

Smaller group caps (g40-g320 measured), low-F/high-M builders, in-group CSE,
the old switch-based dirty commit, PGO+dirty/chunk4 combinations, and any
unguided retry of those. Also do not touch Verilator itself, #9479, or open
PRs.

## 4. Hypotheses and ownership

| # | hypothesis | workflow | expected |
|---|---|---|---|
| H1 | intra-group sub-cone activation: per-node seed bits inside a group, conservative (no compare) propagation, locals stay locals | P2 | 20-40% if n_eval/n <= 0.5 |
| H2 | activity-aware grouping: DP objective uses measured per-group entry probability and correlation instead of cut edges alone | P2 (after P1 data), P1 supplies data | 5-15% |
| H3 | EIR algebra: kill ops with measured payoff (`zext(slice)`, `slice(mux)`, `eq(const)`, `mux(const,mux)`), wide-lane specialization | P3 | 5-15% |
| H4 | build/layout: LTO, PGO, branch hints/expect, hot/cold, alignment, chunk tuning | P4 | plain 2-8%, PGO up to 25% |
| H5 | wide-lane overuse (515 wide values, 217 > 128 bit) | P3 | 2-5% |

P1 is read-only instrumentation and is the gate for P2/H1 and H2. P3 and P4
are independent of P1 and may start once their prerequisites are in place.

## 5. Workflows

All worktrees were created from master `793067e`. Each worker owns exactly
one worktree/branch, writes `STATUS.md`, commits and pushes its own branch,
and never edits another workflow's tree. The lead merges winners into
`s3-lead` and runs the gate.

### P1 `p1-profile` / `/home/abc/gsim-sv-proto-p1`

Read-only/instrumentation. Produce `P1-PROFILE.md`:

1. Phase split per cycle: pre-edge settle vs commit vs post-edge settle
   (`__rdtsc` accumulated, <=0.5% overhead), and how much of settle is the
   top few groups vs the long tail.
2. Per-node activity inside active groups: for every materialized node, the
   value-change count and the conservative-evaluation count (a node is
   evaluated iff one of its leaves changed / its producer was evaluated).
   Report the distribution of `n_eval/n` per group entry, weighted by
   entries and by ops, and by node width class and op count.
3. Exact prediction of A under per-node gating, both lower bound (actual
   value changes) and conservative (what P2 will emit), plus predicted
   wall from the calibrated cost model.
4. Calibration of `c_test`/`c_disp`/`c_op` from measured models (the g320
   baseline plus a small synthetic dispatch microbenchmark), and a
   `--profile-nodes` codegen prototype kept in `experiments/` (not merged).
5. Go/no-go for P2 with the numbers from 3.1.

Instrumentation overhead is allowed and must be disclosed; the instrumented
model is never the performance candidate. Validate the instrumented model's
semantics on the 200k prefix before trusting counters.

### P2 `p2-subcone` / `/home/abc/gsim-sv-proto-p2`

Depends on P1 go. Production-quality implementation of H1 in
`gen/eir/codegen.py` (opt-in flag, default off until proven):

- Per-group intra-group dirty mask (`uint32_t` is enough for <=35 nodes),
  seeds precomputed per (producer field, consumer group) so an activation
  sets `active bit + seed mask` in one step.
- Conservative propagation: evaluating a node sets the masks of its
  same-group consumers; no value compare and no new fields for group
  locals. Cross-group fields keep the existing compare/activate path.
- Two dispatch forms, measured: ordered `if (m & bit)` chain, and
  `while (m) { b = ctz; table[b](); }`-style dispatch. Pick on wall.
- Optional H2: re-run the grouping DP with measured per-group entry
  probability from P1 (`sum c_chk + p_g * c_op * s_g`) only after H1 is
  measured; publish the group artifact used.

Acceptance: 200k prefix identical, full NPC correct, 3-round interleaved
A/B, `.text`/RSS reported, >2% regression with no explanation = discard.

### P3 `p3-expr` / `/home/abc/gsim-sv-proto-p3`

Count first, then implement in `gen/eir/opt.py` only (do not touch the
codegen skeleton P2 owns):

- Operand/op histograms for `slice(mux)`, `zext(slice)`, `mux(const,mux)`,
  `eq(const)`, `and`/`or` with constant, redundant masks; report how many
  ops each rewrite actually removes from the **active-weighted** total, not
  from F.
- Wide lanes: which of the 515 wide values are >128 bit; whether
  `unsigned _BitInt` (GCC 16 supports it, GSIM uses it) beats
  `GsimWideT<N>` on the 71/128/1017-bit classes; whether any wide lane can
  be narrowed by used-bits analysis without the Stage 1 boot failure.
- Every rewrite must keep flatten-equivalence tests green and the 200k
  prefix identical before a full run.

### P4 `p4-build` / `/home/abc/gsim-sv-proto-p4`

Build/layout only; does not edit `gen/eir/codegen.py` until the lead asks
(after P2/P3 merge, P4 may carry a small emission-hint patch).

- Deliver `bench/build_matrix.py`: one command that takes a model dir and
  runs prefix correctness, full-image correctness, and 3-round interleaved
  A/B, with `.text`, RSS, compile time. This becomes the shared harness.
- Plain `-O3` matrix: `-O2`, `-O3`, `-flto`, `-fno-plt`, `-fno-exceptions
  -fno-rtti`, `-march=x86-64-v2/v3`, `-funroll-loops`, `-fipa-pta`,
  alignment/param sweep. Report plain-only wins separately.
- PGO: retrain on the first 200k of the same image, with and without LTO,
  at chunk 4/8. Report PGO-only.
- Static layout experiments (expect/hot-cold, reordering group bodies by
  activity) live in a separate patch series on this branch and are reported
  as plain-build candidates only after the lead integrates them.

## 6. Measurement protocol (all workflows)

- Builds `-j2`, inside `flock /home/abc/gsim-probe/build.lock`; one NPC or
  benchmark at a time; `free -g` before each step; stop if available < 6 GB.
  Put models/objects under the worktree's `out/`, not `/tmp`.
- Candidate: 200k prefix byte-identical to the golden prefix, then full NPC
  golden checks. Only then a 3-round interleaved A/B (`taskset -c 2`, same
  image) against Verilator/GSIM plus the Stage 2 baseline binary. Never
  report a prefix-only number as a result.
- Report median and min/max, `.text`, RSS, model source size, compile time.
- A candidate with a reproducible >2% wall regression that cannot be
  reverted is discarded.
- Machine noise: the host shows 1-2% run-to-run scatter; a claimed win needs
  >= 2% median movement in all three rounds and a consistent direction.

## 7. Stop rules

- P1 predicted gain < 5% -> cancel P2.
- If two independent directions both fail to produce > 5% real wall after
  their timebox, stop the program and write the negative result.
- Any correctness failure on the full image is a hard stop for that
  candidate (no partial credit for prefix-only correctness).
- Timebox: P1 measurement 1 day; first effective change 1-2 days; total 3-4
  days.

## 8. Reporting

- Per workflow: `STATUS.md` with state, commands, measured tables, raw log
  paths, and next steps. Raw logs committed under
  `bench/results/stage3/<workflow>/`.
- Lead: `P1-PROFILE.md` go/no-go, first valid candidate (prefix + full +
  3-round A/B + `.text` + RSS), Gate A/B verdict, and the
  effective/ineffective lever list. Final `STAGE3-REPORT.md` on
  `s3-lead`, merged into master only after the gate decision.
