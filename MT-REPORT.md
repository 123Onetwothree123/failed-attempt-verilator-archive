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
| **T=1 prototype, clang `-O3` (gate)** | **4.583** | **2.79x** | 1,510,403 | golden |

The MT target is to beat the same-thread-count Verilator (G3) and reach
T=4 <= 4.583/1.8 = **2.546 s** (G2, relative to the clang T=1) or better.
The 1.98x design target is **2.31 s**, which would also beat GSIM 2.870 s.
Note: a 1.2x MT result is 3.82 s -- it beats Verilator T=4 but not GSIM.
Lead independently measured clang T=1 at 4.569/4.612/4.615 s (median 4.612)
with `.text` 1,094,789 B.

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
  K=64 wins. T=4 predicted 2.95 s (serial commit, empty pre elided) /
  2.53 s (4-thread commit). Cross-slice activations 174.8/phase; the
  unmodelled cache-line cost is the main risk.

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
- **Commit**: per-slice dirty lists; commit runs on all threads (each reg
  belongs to one slice), reg-change activations go to plain per-thread
  `cseed` rows, one barrier (the post-phase gate), then post settle drains.
  Memory writes and side effects stay serial.
- **Pre-edge**: skipped when `inputs_dirty_` is clear (T>1 only).
- **T=1**: the original generated code path, byte-identical
  (`model.cpp` sha `3fb68096a45b45fe087ef2925be3d3e8607437e5fda6b0c6315d7b113c82a113`).

## 4. Gate (to fill)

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
