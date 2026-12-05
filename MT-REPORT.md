# MT report: multi-threaded EIR simulator on Stage 4b (maskor + g192)

Status: draft; gate section filled after M2/M3. Date: 2026-12-06. Lead
worktree `/home/abc/gsim-sv-proto-mtlead`, branch `mt-lead`. Base master
`7970ffd` (Stage 4b: maskor default, g192 default). Correctness is
bit-identical; performance is compared at the same thread count.

## 1. Baseline and target

| build | wall s | vs Verilator | cycles | correctness |
|---|---:|---:|---:|---|
| Verilator single-thread | 12.761 | 1.00x | 1,510,403 | golden |
| Verilator `--threads 4` | 7.01 | 1.82x | 1,510,403 | golden |
| GSIM (single-thread, no MT) | 2.870 | 4.45x | 1,510,403 | golden |
| T=1 prototype, GCC `-O3` | 5.063 | 2.52x | 1,510,403 | golden |
| T=1 prototype, clang `-O3` (P6) | 4.583 | 2.79x | 1,510,403 | golden |
| T=1 prototype, GCC + P7 | 4.1788 | 3.01x | 1,510,403 | golden |
| **T=1 prototype, clang + P7 (Gate)** | **3.9015** | **3.27x** | 1,510,403 | golden |
| **T=1 prototype, GCC + P7 + PGO (release)** | **2.9758** | **4.29x** | 1,510,403 | golden, workload-specific |

The MT target is to beat the same-thread-count Verilator (G3) and reach
T=4 <= T1/1.8 (**2.168 s** at 3.9015 s; **1.97 s** for 1.98x). GSIM is
2.870 s, so MT needs >=1.36x to beat it. A 1.5x MT result is ~2.60 s --
it beats Verilator T=4 and GSIM but not G2. P7 changes the commit candidate
table (24 candidates/step instead of 583), so MT adopts the producer-side
candidate list; parallel commit is deprioritized. PGO is the release
candidate (GCC `-fprofile-generate` -> 200k-cycle train -> `-fprofile-use
-fprofile-correction`), with the profile trained on the MT binary; PGO is
workload-specific and reported separately, never as the plain default.

## 2. Measurements that drove the design

- The frozen maskor+g192 model settles in exactly **one pass**: 0 leftover
  activity words, 0 backward activations over 1,514,230 settle calls. Pre-edge
  settle is 3.3e-5 of ops and can be elided when no input setter ran.
- g192: **795 groups / 100 activity words**, 91 topological levels (max width
  26), 4,356 cross-group value edges, max fanout 161, A=21,494 ops/cycle,
  G=136.2 active groups/cycle, one real component plus one singleton.
- Level-synchronous MT is dead: 90+ levels need >200 barriers/cycle. A
  contiguous split leaves >=1 slice idle on 77.5% of g320 cycles and is
  imbalanced. **Block-cyclic owner maps** fix per-cycle balance.
- Barrier on 4 dedicated cores: **215 ns** (spin + yield, padded).
- Partition scan on g192+maskor (K = number of runs; run r -> slice r%4):
  K=64 wins. With clang+P7 costs (OP 0.1181 ns, PRE 2 ns, COMMIT 36 ns):
  work 1.434 s, barrier 2.429 passes x 222 ns = **0.817 s**, serial 0.058 s,
  base prediction **2.30 s** (1.99x), widefix 2.44 s.
- **The decisive cost is cross-slice traffic**, not barriers or work. M1's
  realistic-layout bench (5,201 fields / ~480 lines, 4x4x104 padded inbox,
  44 edges/thread/phase) gives **2.102 us/phase extra**: drain 1.154,
  edge 0.948, barrier 0.314. With *unconditional* per-word `exchange`, that
  predicts 5.01 s at T=4; with drain and edge batching it is much lower. The
  drain is not intrinsic: zero words need only a plain load, and a per-target
  non-zero-word summary cuts 120 RMWs to ~8 loads + ~10 exchanges. M2 is
  implementing load-first drain, per-target batching, and a double-buffered
  plain inbox for defer.
- Budget view: G2 (2.17 s) needs work+barrier <= 2.25 s with essentially zero
  cross traffic, so G2 is unlikely. Beating GSIM (2.870 s) needs a 1.36x MT
  result, i.e. T=4 <= 2.87 s; that is reachable if drain/edge overhead is
  brought below ~0.5 s.

## 3. Selected design

- **Owner map**: block-cyclic, 64 runs of 12-13 groups, 199/199/199/198
  groups per slice, 1.1% static-op spread. Published as
  `bench/results/mt/owner_map_t4_k64.json` (795-byte `owner[]`).
- **Settle**: every thread scans its ~40 owned activity words per pass, local
  `f` absorbs same-word activations, cross-slice activations go to a padded
  per-(producer,target) atomic inbox (`if (_t) fetch_or(mask, release)`), the
  target drains with `exchange(0, acquire)`. A barrier with a cross-count OR
  ends each pass; repeat until zero. Poll mode absorbs early cross-slice
  activations in the same pass.
- **Fields**: cross-slice fields are `std::atomic<T>` with relaxed load/store;
  same-slice fields stay plain. maskor's branchless form is preserved except
  for the guarded cross-slice `fetch_or`.
- **Commit (P7)**: MT adopts P7's producer-side candidate list
  (`--commit-changed`): a reg is appended to its slice's `dr` list only when
  `_n != reg`, so g192 commits ~24 candidates/step instead of 583. Commit
  stays serial; parallel commit is deprioritized because P7 already removed
  the scan. `--lazy-pre` is the same `in_dirty_` mechanism MT uses; `step()`
  runs pre settle only when an input setter changed a value.
- **Pre-edge**: skipped when `in_dirty_` is clear (T>1 uses the P7 flag).
- **T=1**: the original generated code path, byte-identical to the P7 g192
  source (`model.cpp` sha `da14bec0...` with lazy-pre+commit-changed).
- **PGO (release candidate)**: GCC `-fprofile-generate` -> train 200k cycles
  on the MT binary -> `-fprofile-use -fprofile-correction`. Reported as a
  separate column from clang plain; the profile is workload-specific to the
  first 200k cycles of the same image. Clang PGO is a no-op and is not used.

## 4. Gate (to fill)

### 4.1 Interim measurement log (2026-12-06)

- T=2 with the per-word atomic inbox (K=64, 2,810 cross fields): **10.871 s,
  0.359x** (golden, both defer and poll). Counters: 2.04 passes/cycle,
  14.7 non-zero exchanges/cycle, 22 batching `fetch_or`s/cycle, 142.6 group
  evaluations/cycle (only 1.16x the T=1 evaluation count). The slowdown is
  not extra work; it is ~37 cross-core atomic RMWs per cycle.
- A skewed T=2 partition (26 cross fields) is ~1.09x on the prefix but is
  essentially serial (794+1 groups), so it cannot scale.
- M1's Pareto with the measured 3.029 ms/cross-field (atomic version):
  T=2 best 0.99x, T=4 best 0.70x. Static T=4 analysis: no partition has
  both cross <500 fields and balance <1.5; G2 (2.17 s) is below the
  work+barrier floor (2.30 s) even with zero cross traffic.
- M2 is testing a 795-bit double-buffered plain pending bitmap, which
  replaces the per-word atomic RMWs with ~4-8 cache-line transfers per pass.
  M1 is recomputing the Pareto at 0.1-1.5 ms/cross-field. The final gate
  number depends on that experiment; if the bitmap cannot reach 1.3x at T=4,
  the program stops with a communication-bound negative result.

| T | prototype wall s | speedup vs T=1 | vs Verilator T | golden prefix/full |
|---:|---:|---:|---:|---|
| 1 | | 1.00x | | |
| 2 | | | | |
| 4 | | | | |
| 8 | | | | |

- G1 (bit-identical T=2/4/8, prefix + full): TBD.
- G2 (T=4 <= 3.4 s): TBD.
- G3 (T=4 <= Verilator T=4 7.01 s): TBD.
- Stretch (T=4 <= 2.870 s): TBD.

## 5. Branches and reproducibility

| branch | worktree | purpose |
|---|---|---|
| `mt-lead` | `/home/abc/gsim-sv-proto-mtlead` | program, merge, gate, report |
| `m1-design` | `/home/abc/gsim-sv-proto-m1` | measurement, design, owner maps |
| `m2-mt` | `/home/abc/gsim-sv-proto-m2` | MT codegen |
| `m3-bench` | `/home/abc/gsim-sv-proto-m3` | correctness + fair A/B |

TBD: exact build/A-B commands and artifact paths after the gate.

## 6. Revised objective (2026-12-06)

G2 (1.8x) is withdrawn: the T=4 work+barrier floor (~2.30 s) already exceeds
the 2.17 s G2 threshold with zero cross-slice traffic, so no communication
optimization can meet it. The program now ships the best measured point:
if T=2 or T=4 reaches >=1.15x vs T=1, that thread count is the MT release
point; otherwise the result is negative and T=1 is kept. T=4 is only reported
if it is faster than T=2. GCC PGO + MT is a separate release candidate
(profile trained on the MT binary; workload-specific) if it is >=5% faster
than clang + MT.
