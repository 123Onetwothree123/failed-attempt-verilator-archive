# MT design: measurements and selected scheme

Date: 2026-12-05. Owner: M1. Worktree `/home/abc/gsim-sv-proto-m1`, branch
`m1-design`, base `47c82eb`. Scope: measurement and design only; no parallel
model code. Inputs are the frozen Stage 2 code point
(`out/eir/npc.eir.json` sha `6da3283d...`, `npc.groups.g320.json` sha
`c152102b...`) and the frozen T=1 model regenerated from them (source sha
`b8889a79...`).

**Headline.** Option A is dead by construction (90 dependency levels, 90-115
barriers per settle phase even after wave merging). Option C has no
parallelism (one weakly connected component). Option B is implementable: its
measured best is **1.20x at T=4** (5.07 s) with a 220 ns barrier and the
optimistic same-pass absorption model; **eliding the empty pre settle raises it
to 1.32x** (4.63 s), the stop-rule boundary. The one-pass fine-grained
wavefront bound is 1.27x, or **1.40x with the pre settle elided**. The
barrier-free ceiling of the barrier schedule is 1.54x and the ideal single-pass,
perfectly balanced ceiling is 2.06x, so **G2 (1.8x) is out of reach by a wide
margin**; the stop rule is only avoided by the pre-phase elision. The
synchronisation and re-evaluation cost exceeds the benefit at group granularity
on this image.

The frozen T=1 model is exactly one settle pass: every recorded activation
targets a later group and no active bit is ever left over (0/203,827 pre and
post settle calls on the 200 k prefix; 0/1,514,230 on the full image). The
pre-edge settle evaluates 3.3e-5 of all ops; the post-edge settle is 99.997%.

## 1. What was measured and how

| # | artifact | script / command | raw data |
|---|---|---|---|
| 1 | settle passes, per-phase groups/ops, activation edges | `bench/mt/trace_active.py` | `out/mt/trace_full_count.bin`, `out/mt/trace_prefix_200k.bin`, `bench/results/mt/trace_summary_{full,prefix}.json` |
| 2 | group DAG, levels, waves, fanout, fields | `bench/mt/dag.py` | `bench/results/mt/dag.json` |
| 3 | per-group fields, cross-slice fields | `bench/mt/dag.py`, `bench/mt/partition_fields.py` | `bench/results/mt/dag.json`, `partition_fields.json` |
| 4 | barrier ns, T=1..8, 0/250 ops | `bench/mt/barrier_bench.cpp` | `bench/results/mt/barrier_summary.csv` |
| 5 | Verilator MT T=1/2/4/8 | `bench/mt/verilator_mt.sh` | `bench/results/mt/verilator/` |
| 6 | partition replay | `bench/mt/sim_partition.py` | `bench/results/mt/partition_sim.json` |
| 7 | T=1 byte identity | `cmp` against the frozen source | `bench/results/mt/` |

Instrumentation is a measurement-only generator mode, `--profile-mt
none|full|count` (default `none`). With `none` the emitted `model.cpp` and
`model.h` are byte-identical to the frozen model (verified with `cmp`). `full`
records, per settle call, the phase, entry seed mask, the evaluated-group mask,
the unique cross-group activation targets `(src,dst)`, and the op count;
`count` records the counters and the whole-run eval/pair histograms only.
`GSIM_MT_TRACE=<path>` turns it on at run time; `GSIM_MT_MODE=count` selects
count mode.

The profile run is bit-identical on the golden image (UART 513 B sha
`0a299bbf...`, 1,510,403 cycles, good trap) and costs 9.8 s user vs 6.07 s for
the plain model, because every active group and every activation is recorded.
The full-image count trace is 70.7 MB; the 200 k-cycle full-edge trace is
217 MB.

## 2. Settle structure (task 1)

Per settle call, the frozen model walks 65 activity words once, in group-id
order, and clears each visited word. Group ids are topological, so a producer
is always evaluated before its consumers; an activation to the same word sets
a bit at a higher position, which the same walk still visits. This makes one
pass exact. Instrumentation confirms it at run time: every activation target
is in the evaluated mask of its own settle call (`second_pass_records = 0`),
every `dst > src`, and `leftover_words = 0` everywhere.

| phase | settle calls (full image) | groups evaluated / call | ops / call | ops share | leftover |
|---|---:|---:|---:|---:|---:|
| pre-edge | 1,514,230 | 0.003 (max 518, first cycle) | 0.82 | 0.003% | 0 |
| post-edge | 1,514,230 | 103.4 (p50 67, p90 237, max 409) | 25,017.7 (p50 17.1 k, p90 45.5 k) | 99.997% | 0 |

Full-image totals: 37,883,796,357 primitive ops over 1,514,230 step calls
(25,018.5 ops/cycle; the Step 2 `A` of 25,082 differs only by cycle count).
156,565,491 group evaluations post-edge (4,464 pre-edge); the evaluated-group
count equals the active-group count because the frozen model never re-enters a
group. 326,413,814 cross-group activation records (567 of them in the first
pre-edge settle); 2,644 of the 518x518 group pairs ever fire. Per group: every group is evaluated at least once, max
1,510,406, mean 302,259 evaluations.

Pass distribution: **1 pass for 100% of pre and post settle calls**, on both
the 200 k prefix and the full image. There is no 2-pass or 3-pass case in the
frozen model, and no reverse activation.

Pre-edge activations come only from the RAM-init input setters (3,807 cycles)
and a handful of other input changes; the other 1.51 M pre-edge calls still
scan the 65 activity words, which is the 1.78% serial cost measured in Stage 3.
In MT it is one barrier per cycle unless M2 elides it when no input changed.

## 3. Group DAG (task 2)

Independent recomputation from the EIR and group files (only the op weights are
taken from the same generator accounting; every edge, level and field count is
recomputed here). Script: `python3 bench/mt/dag.py ...`.

| metric | value | lead §1.1 |
|---|---:|---:|
| groups | 518 | 518 |
| unique cross-group value edges | 3,105 | 3,105 |
| value leaf edges | 36,144 | 23,092 (E3 cut) |
| topological levels (longest path) | **90** | 90 |
| max groups in a level | **24** (level 47) | 24 |
| max static ops in a level | 6,680 (level 47) | 6.7 k |
| weakly connected components | **1** | 1 |
| max fanout (distinct consumer groups) | **159** (group 135) | 159 |
| max fanin | **26** (group 45; also 103) | 26 |
| longest static chain | 90 groups, 23,565 ops | — |

The lead's pre-analysis is confirmed exactly. Levels 19-28 are single-group
chains; the wide levels are 43-50 (14-24 groups, 3.7-6.7 k static ops). The
largest group by op weight is 320 ops (group 101); the mean is 244.3. All
3,105 value edges cross at least one level (568 jump exactly one level; the
maximum jump is 89 levels), which is why level/wave scheduling has no slack. Since
the poset height is 90, Dilworth gives a lower bound of **90 antichain waves**
to cover the DAG; a wave-limited list schedule needs:

| wave budget (ops) | waves | max wave load |
|---|---:|---:|
| none | 90 | 6,680 |
| 640 (T=2, 320 ops/thread) | 216 | 640 |
| 1,280 (T=4) | 115 | 1,280 |
| 2,560 (T=8) | 92 | 2,542 |
| 4,000 | 90 | 3,980 |

Option A therefore needs 115 barriers per settle phase at T=4, i.e. ~230 per
cycle. At the measured 220 ns/barrier that is 76 s of barrier time over 1.51 M
cycles before any work. **A is discarded.**

The static chain (23,565 ops) is not the binding critical path: on the actual
trace the *dynamic* critical path of the active subgraph is 2,292 ops/phase
mean (p50 1,753; p90 4,010; max 11,619), because the groups on the long static
chain are rarely active together. The dynamic critical path does not bind at
T=4 (the per-slice active work is larger), but it caps very wide thread counts.

## 4. Fields, edges and hazards (task 3)

| metric | value |
|---|---:|
| cross-group (field, consumer-group) pairs | 12,346 |
| fields with at least one cross-group reader | 4,321 |
| cross-group field reads (leaf references) | 23,092 |
| backward field pairs (reader group < writer group) | **0** |
| reg state edges (reg-owner group -> reader group) | 1,314 |
| input activation edges (input var -> reader group) | 147 |

WAR: a field has exactly one writer group, and every value edge goes forward in
group id, so there is no write-after-read *ordering* hazard on a field. The
real hazard is concurrent read/write of a cross-slice field in the same pass.
The count of those fields for the selected partition is in section 6.

Supernodes (static fanout > 100): group 135 (fanout 159, 120 ops, 35 output
fields, 1,355 cross consumers) and group 137 (fanout 128, 256 ops, 32 output
fields, 917 cross consumers). Active fanout from the full-image pair
histogram: groups 137, 135, 136, 139, 8, 138, 3, 21, 7, 140 (top 10, 6.9-29.2 M
activations each). These six consecutive groups are the hot front of the
datapath and dominate cross-slice traffic.

Static-ops-balanced contiguous partitions (8-group-word aligned):

| T | ranges | static ops per slice | cross group pairs | cross field reads | unique cross fields (class 0/1/wide) |
|---:|---|---|---:|---:|---:|
| 2 | 0-255, 256-517 | 62,950 / 63,586 | 1,175 | 4,063 | 1,996 (1,991/3/2) |
| 4 | 0-143, 144-263, 264-375, 376-517 | 32.6/32.5/30.5/30.8 k | 1,893 | 7,499 | 2,512 (2,507/3/2) |
| 8 | 8 x ~65 groups | 14.8-16.6 k | 2,200 | 8,543 | 3,007 (2,996/9/2) |

So a static partition puts 61% of the value group pairs across a boundary at
T=4, and 2,512 fields need cross-slice access. Of those, only 5 are wider than
64 bits (widths 71, 71, 127, 138, 1017), so a relaxed 64-bit atomic field is
the dominant case and is a plain load/store on x86. The selected
activation-balanced partition has 6 wider fields (71, 71, 71, 127, 138,
1017).

## 5. Barrier cost (task 4)

`bench/mt/barrier_bench.cpp`, cores `3,4,5` (three dedicated cores; T=4/8 are
oversubscribed and marked). Three runs, median ns/barrier:

| T | spin (padded) | spin + fetch_or OR | spin + yield | dissemination | condvar |
|---:|---:|---:|---:|---:|---:|
| 1 | 6.6 | 15.3 | 6.6 | 1.1 | 5.9 |
| 2 | 293 | 367 | **98** | **98** | 12,369 |
| 3 | 549 | 635 | **165** | 238 | 14,928 |
| 4* | 4.0e6 | 4.0e6 | 11.7e3 | — | 15.9e3 |
| 8* | 8.0e6 | 8.0e6 | 24.0e3 | — | 19.3e3 |

The dissemination T=3 point is from `bench/results/mt/barrier/dissemination_run.csv`;
the other columns are the medians of the three `run*.csv` files.
`*` oversubscribed: 4 or 8 spinning threads on 3 cores. A pure spin barrier
then waits for a scheduler time slice (~4 ms/barrier at T=4) and is unusable.
The table is the strongest resource constraint of the design: **M2 must never
run more spinning threads than dedicated cores.** With `sched_yield` backoff
the oversubscribed case falls to 12-24 us/barrier, still far above budget.

Candidate for M2: padded sense-reversing spin with a `pause` loop and
`sched_yield` every 1024 spins, plus per-thread OR slots (no `fetch_or` on the
hot line). Measured cost at dedicated-core T=3 is 165 ns; T=4 is extrapolated
at 200-250 ns because the fourth dedicated core was not available in M1. The
condition-variable barrier is 10-16 us at T>=2 and is rejected for the hot
loop.

Budget with 220 ns/barrier: one pre barrier plus 2-3 post passes per cycle is
3.3 barriers/cycle = 0.73 us/cycle = **1.11 s over the full image**, 18% of the
serial wall, before any work. At 100 ns it would be 0.5 s. Per-cycle budget:

| barriers/cycle | T=2, 100 ns | T=4, 220 ns | T=8, 420 ns |
|---:|---:|---:|---:|
| 1 | 0.10 us (2.5%) | 0.22 us (5.4%) | 0.42 us (10.3%) |
| 2 | 0.20 us (4.9%) | 0.44 us (10.8%) | 0.84 us (20.7%) |
| 3 | 0.30 us (7.4%) | 0.66 us (16.2%) | 1.26 us (31.0%) |

(percent of the 4.04 us serial cycle).

## 6. Partition replay (task 6)

`bench/mt/sim_partition.py` replays the recorded 200 k-cycle activation graph.
Per pass, each slice evaluates its active groups in id order; same-slice
activations are absorbed; cross-slice activations are either absorbed when the
producer finishes before the consumer slice reaches the target ("optimistic",
the MT-PROGRAM §4.6 model) or deferred to the next pass ("defer", a
drain-at-pass-start inbox). "pull" waits for active predecessors and evaluates
each group once; "gates" is a one-pass fine-grained wavefront bound (see 6.2).
Wall model: `n_cycles * (452 ns serial pre+commit) + 0.1441 ns * sum over
passes of the slowest slice's active ops + barriers * barrier ns`. The serial
constants are calibrated so the T=1 model reproduces the 6.111 s baseline
(0.684 s serial + 5.43 s op work).

### 6.1 Contiguous slices, T=4

20,000 sampled program cycles (of 200 k), barrier 220 ns. `work` is the mean
sum over passes of the slowest slice's active ops per cycle; `ideal` is the
same at one pass; `imb` is max/mean of per-slice active ops per cycle. The
crossing count is per settle phase; the pre phase adds one pass with ~0 work
and ~0 crossings, so the per-cycle crossing count is the post value and the
per-cycle barrier count is 1 + post passes.

| partition | policy | 1/2/3/4 passes | cross edges/phase | work | ideal | imb | wall | speedup |
|---|---|---|---:|---:|---:|---:|---:|---:|
| static ops | optimistic | 1321/13892/751/4036 | 129 | 17,243 | 10,993 | 2.23 | 5.57 s | 1.10x |
| static ops | defer | 6/15185/108/4701 | 129 | 20,444 | 10,993 | 2.00 | 6.30 s | 0.97x |
| group count | optimistic | 1316/13861/551/4272 | 86 | 17,732 | — | 2.24 | 5.68 s | 1.08x |
| **active balanced** | **optimistic** | **2686/8097/9217** | **102** | **15,033** | **10,538** | **1.71** | **5.07 s** | **1.20x** |
| active balanced | defer | 6/10014/9980 | 102 | 17,260 | 10,538 | 1.74 | 5.62 s | 1.09x |
| active balanced | pull | 6/657/16942/2395 | 102 | 18,361 | 10,538 | 1.72 | 6.05 s | 1.01x |

T=2 (best active balanced): 1/2 passes 1321/18679, work 19,667, wall 5.42 s,
**1.13x**. T=8 (best active balanced): 1146/6683/9078/3025/68, work 10,503,
wall 5.34 s, **1.15x** with a 420 ns barrier extrapolation; at 500 ns it falls
to 1.06x, so T=8 is barrier-dominated and needs the dedicated-core
measurement.

Pre-phase elision: the timed loop sets no inputs, so the pre settle is a no-op
after RAM init (3,807 cycles). Removing one barrier and the 72 ns scan per
cycle gives B 4.63 s (**1.32x**) and gates 4.37 s (**1.40x**); at T=8 gates is
3.50 s (1.75x). This is a required M2 optimisation, not part of the 1.20x
table above.

Barrier sensitivity at T=4 (active balanced, optimistic; everything else
fixed): 0 ns -> 3.96 s (1.54x), 100 ns -> 4.47 s (1.37x), 220 ns -> 5.07 s
(1.20x), 250 ns -> 5.22 s (1.17x). The stop-rule verdict holds for the measured
98-165 ns T=2/T=3 barrier and for any plausible dedicated-core T=4 value; only
a barrier below ~145 ns would cross 1.3x.

The selected partition is the activation-balanced one: it minimises the
sum of full-image cross-slice activation weights subject to every slice's
average active ops within 5% of the mean. Its ranges at T=4 are
`[0,88) [88,200) [200,400) [400,518)`; static ops are deliberately unbalanced
(18.4/29.0/55.3/23.8 k) because average active ops are balanced
(6.16/6.47/6.31/6.08 k). Cross-slice fields: 1,925 unique (class 0: 1,919,
class 1: 4, wide: 2), 5,673 field/reader-group pairs. The cross-slice matrix is
`0->1 403, 0->3 1806, 1->2 2666, 1->3 528, 2->3 270`: most traffic jumps over
one or two slices, which is why even the balanced partition needs 2-3 passes.

### 6.2 Why the passes cost so much, and the one-pass bound

The unit of re-evaluation is a whole group (~250 ops). In the optimistic model
almost every phase has at least one late cross-slice edge, so 93% of phases run
2-3 passes and the deferred groups are evaluated twice. The ideal one-pass
work at T=4 is 10,538 ops/cycle; the actual schedule spends 15,033. The actual
work alone, with a free barrier, is 1.54x; the barrier brings it to 1.20x. The
ideal single-pass, zero-barrier ceiling is 2.06x.

A fine-grained wavefront ("gates": each group waits for its cross-slice
producers with per-slice progress words instead of a barrier per pass) keeps
one pass. Its optimistic bound is the per-phase completion time of the dynamic
gate DAG, not the sum of per-pass maxima. Measured at T=4 (active balanced,
20 k cycles): one pass always, completion 15,850 ops/cycle, wall 4.81 s,
**1.27x**; at T=8: 10,481 ops, 4.24 s, 1.44x. The gate waits are on static
cross-slice predecessors, so a consumer waits for the producer slice to pass
the pred even when the pred is inactive; that is why the one-pass bound is no
better than the barrier model. The bound also ignores producer stalls and all
cache-line traffic, so it is an upper bound, not a forecast.

## 7. Verilator MT baseline (task 5)

Same image, `bench/mt/verilator_mt.sh`, isolated `NPC_OBJ_DIR`/`BIN_NPC`
overrides so the existing single-thread binary is untouched (verified by
sha256 before/after; see `bench/results/mt/verilator/tN.build.meta`).
`CONFIG_SIM_THREADS=N` is a make override; it is **not** part of the config
hash, so without the path overrides the MT build would overwrite the
single-thread build directory.

| build | binary | wall 1/2/3 | UART | notes |
|---|---|---:|---|---|
| T=1 (reference) | `.../ysyx_26030103_npc` | 12.60 s (12.54/12.60/12.70) | golden | same cores 3,4,5 |
| T=2 | `out/mt/verilator/t2/npc_t2` | 9.64 s (9.50/9.64/10.33) | golden | `--threads 2`, user/wall 2.0, 1.31x |
| T=4 | `out/mt/verilator/t4/npc_t4` | 7.40 s (7.39/7.40/7.45) | golden | `--threads 4`, user/wall 2.97, 1.70x; 4 threads on 3 cores |
| T=8 | `out/mt/verilator/t8/npc_t8` | 7.47 s (7.41/7.47/7.48) | golden | same sha as t4 (763da4), 1.69x; design exposes <=4 mtasks |

Every Verilator run, T=1..8: `HIT GOOD TRAP`, PC `0x80003aa6`, 1,510,403
cycles, 513-byte UART sha `0a299bbf...`. The T=8 binary being byte-identical to
T=4 means Verilator's mtask split for this design tops out at four tasks; the
per-thread scaling numbers cannot be improved by adding threads.

Caveat: M1 was restricted to cores 3/4/5, so Verilator T=4 is oversubscribed
(4 threads on 3 cores) and its 1.70x (1.77x against the older 13.10 s Stage 3
reference) is a lower bound; the MT-PROGRAM allows `3,4,5,8` for T=4. M3 must re-run the T=4/T=8 Verilator points on dedicated
cores. Even so, the projected GSIM T=4 (5.07 s) is below Verilator T=4 on the
same three cores (7.40 s), so G3 looks reachable while G2 does not. The T=8
binary is byte-identical to T=4, so this design exposes at most four Verilator
mtasks; more threads cannot help.

## 8. Scheme comparison and selection

| scheme | measured basis | verdict |
|---|---|---|
| **A level-synchronous + wave merge** | 90 levels; 115 waves at 320 ops/thread; 115 barriers/phase | dead: ~230 barriers/cycle, >76 s of barrier time |
| **B contiguous slices + fixed-point** | replay: 1.20x at T=4 (5.07 s), 1.13x T=2, 1.15x T=8 | implementable; misses 1.8x gate and the 1.3x stop rule at the measured barrier |
| **C independent components** | 1 weakly connected component | no parallelism (<=1.0x) |
| D fine-grained wavefront (gates) | one-pass bound: 1.27x T=4, 1.44x T=8 | research option; see section 10, still below the stop rule at T=4 |

**Selection: B with the activation-balanced partition**, because it is the only
scheme with real (if modest) parallelism and a bounded implementation. The
measured expectation is 1.20x at T=4 as specified and 1.32x with the empty-pre
elision; D's one-pass upper bound is 1.27x/1.40x. This is at the 1.3x stop
boundary but far below G2 (1.8x). The honest forecast is **no G2**; whether a
~1.3x prototype is still worth M2 belongs to the lead. Section 9 specifies B
precisely so M2 can implement it; section 10 lists what D would need.

### 8.1 Top risks and mitigations

1. **Cross-core cache-line traffic is not in the wall model.** Each cross-slice
   activation writes a field and a pending bit; the consumer reads them. The
   replay counts ~101 cross-slice activations per phase at T=4, but charges no
   cache-line transfer. A transfer is 40-100 ns on this host; if even 30 per
   cycle are cold, that is +1.2-3.0 us/cycle, which would erase the remaining
   gain. Mitigation: before M2 commits, build a two-slice spike that measures
   one real cross-slice group edge end to end; pad pending words and fields by
   owner; keep the six hot supernodes (135-140) in one slice; abandon if the
   measured cost exceeds 0.2 us/cycle.
2. **Spin barrier vs core count.** The measured barrier is 98 ns at T=2 and
   165 ns at T=3, but 4/8 spinning threads on 3 cores collapse to 4-8 ms per
   barrier. Mitigation: enforce threads <= dedicated cores, pin, use the
   yield-backoff spin barrier, and never benchmark T=4 on 3 cores. If only 3
   cores are available for the final A/B, T=2 is the only usable point.
3. **T=1 regression / correctness.** The MT code must not change the T=1
   source, and the cross-slice fields, inbox words and dirty lists are new
   concurrency state. Mitigation: byte-identity check plus 3-round T=1 A/B;
   serial commit; relax/acquire on pending words; TSan on the 200 k prefix
   before any timing run; golden checks at every T.

A fourth risk, load imbalance, is measured rather than mitigated: the best
contiguous partition still has max/mean per-slice active ops 1.71 at T=4, and
2-3 passes are the norm. A non-contiguous, level-interleaved partition could
balance better but breaks the forward-edge and word-ownership invariants.

## 9. Option B: exact algorithm for M2

### 9.1 Partition and code layout

- Slices are contiguous group ranges aligned to 8-group activity words. At
  T=4 use `[0,88) [88,200) [200,400) [400,518)` (activation-balanced);
  regenerate for other T with `sim_partition.py`'s `word_boundaries`.
- `settle_slice_q()` contains the group bodies of slice `q` only. `settle_cN`
  chunking is kept inside each slice so code size and layout stay close to the
  T=1 model. `stats.json` records ranges, per-slice active ops, cross fields.
- T=1 must still emit the existing `settle_cN()`/`settle()` chain and no MT
  code (section 11).

### 9.2 Activity representation

- Each slice owns a private `uint8_t active_[n_words_q]` (plain, no atomics):
  only its thread writes it. A group activated from inside the slice sets the
  bit directly; the slice walks its own words in id order.
- Cross-slice activation: a per-(producer slice, consumer slice) pending word,
  padded to a cache line. The producer ORs the target bit into its own pending
  word with a plain store (it is the only writer); the consumer drains it at
  pass start with an acquire load, or polls it at word granularity if the
  same-pass optimisation is used. There is no `fetch_or` RMW on a shared line.
- Activation is a bit set, not a counter; multiple changed fields for the same
  consumer collapse. This matches the frozen model's idempotent field writes.

### 9.3 Pass loop and termination

```
for each settle phase:
  pass = 0
  do:
    pass += 1
    drain cross pending words into active_ (acquire)
    for each group in slice in id order:
      if active bit: evaluate group; on each changed field, activate consumers
                    (same slice: set bit; other slice: OR pending target)
    total_cross = spin_barrier_or(cross_count_this_pass)   // release/acquire
    cross_count_this_pass = 0
  while total_cross != 0
```

- The first pass is seeded from input setters (pre) or commit (post). Skip the
  pre phase entirely when no input setter ran since the previous step (a
  single `inputs_dirty_` flag): the harness sets inputs only during RAM
  init/reset, so 1.51 M program cycles avoid one barrier and the 65-word scan.
- Termination is the OR of all slices' cross counts; zero means every
  activation was intra-slice and the phase is a fixed point.
- Passes are 2-3 per cycle in the replay. Worst case is bounded by the number
  of slices (edges only point forward in slice id).
- Optional same-pass absorption (the optimistic replay): poll the producer
  pending word before each activity word; this requires an acquire load per
  word and a per-slice progress rule. It is an optimisation; without it the
  replay's "defer" rows (1.09x) apply. M2 should start with defer (simpler,
  race-free) and only add polling if the measured pass count dominates.

### 9.4 Commit and dirty registers

- Commit stays serial between the two settle phases; input setters stay
  serial. Both may use plain activity writes because no worker runs then.
- Dirty-reg `dr%c_`/`nd%c_`/`dp%c_` become per-slice: each slice appends each
  register at most once per cycle to its own list; commit walks the T lists and
  de-duplicates, or keeps the global `dp` and appends under a serial merge.
- Memory writes, display/fwrite buffers and the finish flag stay in the commit
  thread; group bodies only write their per-sink buffers.

### 9.5 Cross-slice fields and memory order

- Each field whose writer and any reader are in different slices is emitted as
  `std::atomic<T>` with `memory_order_relaxed` load/store. On x86-64 a relaxed
  atomic of an aligned 64-bit value is a plain `mov`; a class-1 value is 16
  bytes (71/127-bit fields use a 16-byte atomic, not a plain mov) and the
  138/1017-bit fields are not lock-free. Keep the six wide fields in the same
  slice as all their readers (partition constraint) or protect them with a
  small seqlock. The selected partition at T=4 has 1,919 class-0 fields and 6
  wider ones (71, 71, 71, 127, 138, 1017 bits).
- No atomic is needed for a field read and written by the same slice.
- The barrier is the phase-level happens-before: writers release before
  arrival, readers acquire after the barrier. Cross-slice activations that are
  absorbed in the same pass need the pending-word release/acquire pair, which
  also orders the field write before the consumer's read (the consumer must
  poll the pending word before reading).
- The dirty lists and the inbox words must not share a cache line.

### 9.6 Thread pool

- `std::thread` pool created once in the constructor, one thread per slice
  (T-1 workers plus the calling thread), pinned with `pthread_setaffinity_np`
  to the benchmark's core set when `GSIM_MT_PIN` is set.
- Spin barrier: padded sense-reversing with `pause` and `sched_yield` every
  1024 spins; per-thread OR slots rather than `fetch_or`.
- Destructor joins; no condition variables in the hot loop.

## 10. Option D (only if the lead overrides the stop rule)

Fine-grained wavefront: no barrier per pass. Each slice publishes a monotonic
progress word (the highest group id it has decided) with release; before
evaluating group `g`, the thread waits (acquire) until every cross-slice
producer's progress has passed it. Edges only point to higher slice ids, so
this cannot deadlock. One pass per phase; the phase time is the critical path
of the dynamic gate DAG. The optimistic bound in `partition_sim.json` ignores
producer stalls and all cache-line traffic; any real implementation pays
roughly one cache-line transfer per gate, which at ~100 gates/cycle is
comparable to the whole op budget. D is a research direction, not a design.

## 11. T=1 invariance (task 7)

`--threads 1` must emit the current model byte-for-byte. M2 must not change,
for the T=1 path:

- `settle_cN()` bodies, the `settle()` call chain, `commit()`, `step()`
  (still exactly `settle(); commit(); settle(); cycle_++;`), the constructor
  and the `model.h` class layout;
- `_activate_lines`, `_set_active_lines`, field arrays `fv*_`, `reg*_`,
  `reg_next_buf*_`, `active_`, dirty `dr/dp/nd`, and the input/port emission;
- group membership, group order, field indices, and `stats.json` keys the
  benchmark compares.

Concretely: gate every new emission on `threads > 1` (or on the profile flag)
and keep the MT runtime in separate emitted files (`mt_runtime.inc` and
per-slice functions) that are only included for `threads > 1`. Do not route
T=1 through the MT path, do not add `<thread>`/`<atomic>` includes or a
destructor to the T=1 header, and do not change `--threads` defaults.
Verification: `cmp` the generated `model.cpp`/`model.h` against
`b8889a79...`/`8439439d...`, then a 3-round `taskset -c 3` A/B against the
frozen source for the golden prefix and full image.

The measurement instrumentation added in M1 (`--profile-mt`) is behind a
non-default flag and already verified byte-identical in the default mode.

## 12. M2 implementation checklist

1. `gen/eir/codegen.py`: add `--threads N` (default 1) and `--partition
   FILE|auto`; compute/read the activation-balanced contiguous partition;
   emit `settle_slice_q()`, the pool, the barrier, per-slice activity and
   dirty lists only when N>1.
2. `gen/eir/rt/mt_runtime.inc` (new): padded spin barrier with OR, slice
   worker loop, pending words, pinning helper.
3. `model.h` (N>1 only): slice index, barrier, inbox words, thread handles,
   destructor; keep `GsimModel` ABI.
4. Cross-slice field emission: `std::atomic<T>` relaxed for the fields in
   `stats.partition.cross_fields`; assert the six wide fields are either
   same-slice or use the documented fallback.
5. Commit: per-slice dirty lists merged serially; no change for N=1.
6. `stats.json`: `threads`, `partition.ranges`, `cross_fields`, `cross_pairs`,
   `pass_model`.
7. `bench/mt/verilator_mt.sh` and a `bench/mt/ab.py` (or M3's harness) for the
   fair T=1/2/4/8 A/B on the same image and cores.
8. Correctness first: 200 k prefix, then full image, then TSan on the prefix
   (`-fsanitize=thread`) before the timing runs.

## 13. Reproduce

All commands run from `/home/abc/gsim-sv-proto-m1`.

```sh
# frozen T=1 model and baseline (core 3)
python3 -m gen.eir.codegen --eir out/eir/npc.eir.json \
  --groups out/eir/npc.groups.g320.json --cap 320 \
  --out out/stage2/final/model_plain --dirty-regs
g++ -O3 -std=c++17 -I out/stage2/final/model_plain \
  out/stage2/final/model_plain/model.cpp bench/npc_main.cpp -o out/mt/npc_t1
taskset -c 3 ./out/mt/npc_t1 <image> 200000 --uart-out out/mt/prefix.uart

# profiling model (measurement only)
python3 -m gen.eir.codegen --eir out/eir/npc.eir.json \
  --groups out/eir/npc.groups.g320.json --cap 320 \
  --out out/mt/model_prof --dirty-regs --profile-mt full
g++ -O3 -std=c++17 -I out/mt/model_prof out/mt/model_prof/model.cpp \
  bench/npc_main.cpp -o out/mt/npc_prof
taskset -c 3 env GSIM_MT_TRACE=out/mt/trace_prefix_200k.bin \
  ./out/mt/npc_prof <image> 200000

python3 bench/mt/trace_active.py --trace out/mt/trace_prefix_200k.bin \
  --out bench/results/mt/trace_summary_prefix.json
python3 bench/mt/dag.py --eir out/eir/npc.eir.json \
  --groups out/eir/npc.groups.g320.json --out bench/results/mt/dag.json
python3 bench/mt/sim_partition.py --dag bench/results/mt/dag.json \
  --full-trace out/mt/trace_full_count.bin \
  --prefix-trace out/mt/trace_prefix_200k.bin \
  --out bench/results/mt/partition_sim.json --sample 20000

g++ -O3 -std=c++17 -pthread bench/mt/barrier_bench.cpp -o out/mt/barrier_bench
taskset -c 3,4,5 ./out/mt/barrier_bench 3,4,5 > bench/results/mt/barrier.csv

# full-image count trace (for the per-cycle means and pair histogram)
taskset -c 3 env GSIM_MT_TRACE=out/mt/trace_full_count.bin GSIM_MT_MODE=count \
  ./out/mt/npc_prof <image> 2000000

bench/mt/verilator_mt.sh build 2 4 8
bench/mt/verilator_mt.sh run 1 2 4 8 3   # T=1 uses the original binary
```

All builds/benchmarks ran under `flock /home/abc/gsim-probe/build.lock`, one
benchmark at a time, builds on cores 3/4/5 with `-j2`, single-thread A/B on
core 3 with `wall/user < 1.15` (baseline 6.111-6.219 s, ratio 1.007).
