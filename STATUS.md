# Status: P6 (clang) + P7 (commit-changed) merged

Two independent wins, both bit-identical, both measured under the shared
bench lock. Details: `P6-REPORT.md`, `P7-REPORT.md`.

| lever | wall (GCC plain) | effect | status |
|---|---:|---:|---|
| P7 `--lazy-pre` | 5.0555 -> 4.9570 | 1.0172x | kept, opt-in |
| P7 `--commit-changed` | 4.9064 -> 4.1779 | 1.1732x | kept, opt-in |
| P7 cumulative | 5.0417 -> 4.1616 | 1.2122x | 3.028x Verilator |
| P6 clang 23 `-O3` (g192) | 5.063 -> 4.583 | 1.0949x | plain best |
| P6 GCC PGO (g192) | 5.063 -> 4.460 | 1.1272x | PGO best |
| P7 + clang 23 `-O3` | 4.179 -> 3.902 | 1.0664x | plain best on P7, >=5% confirmed |
| P7 + GCC PGO | 3.890 -> 2.976 vs clang | 1.3037x | PGO best, 4.29x Verilator |

P7 core finding: the pre-edge settle is a pure empty scan (0.019 live words,
0.023 groups per step) and commit evaluates 582.8 dirty regs to find 24.1
changes (4.13%). Moving the compare to the producer is the single largest
Stage 5 lever. No fixed-point loop exists: one post-edge pass drains.

P6 core finding: compiler choice beats every code/layout/storage experiment;
clang also cuts `.text` 28.6% and compile CPU 3.6x. After P7 the plain clang
advantage is +6.64% (still above the 5% release threshold), while GCC PGO on
the P7 model reaches 2.976 s / 4.29x Verilator (1.3037x over clang).

Correctness: 200k prefix `1d40202d...`, full UART `0a299bbf...` (513 B,
1,510,403 cycles, GOOD TRAP), second image `9a43e64a...`, fixtures 13/13.

## P6 summary

All P6-B..F items are NO-GO: field-width compaction (-21.49%), huge pages
(-1.19% / -1.62%), chunk prefetch (-0.30%), hot sections (-0.18%), group
order hot/cold (-0.95% / -0.90%), explicit SIMD (<=0.46% headroom), clang
PGO (+0.24%), `-march=native` (+1.00%, host-specific), BOLT (tools absent).

## P7 summary

Kept: `--lazy-pre` and `--commit-changed`. No-go, measured: worklist
(1,770 maintenance ops vs 200 checks), 8-word cluster skip (95% clusters
live), switch/computed-goto dispatch (-36% / -6.3%), chunk sizes other than
4 words/function, activity-heat group reorder (1.0003x on full image).

## P7 defaults and clang (final)

- `--lazy-pre` and `--commit-changed` are now the codegen defaults;
  `--no-lazy-pre` / `--no-commit-changed` restore the pre-P7 model
  byte-for-byte. Default g192 source sha `da14bec0...`; 13/13 fixtures pass
  with no flags.
- GCC+P7: 5.0417 -> 4.1616 s, **1.2122x** (5 rounds); second image 1.2190x.
- clang 23 `-O3` on the P7 default model: **3.8873 s**, **1.0565x** over
  GCC+P7 (5 rounds, 1.0511-1.0659), `.text` 1,071,733 B (-27.5%),
  binary 1,086,992 B. Second image: **4.4002 s**, **1.0674x**
  (3 rounds, 1.0594-1.0700), no regression.
- vs references: 3.282x Verilator (12.76 s), 0.738x GSIM (2.87 s).
- The `< 3.5 s` (3.6x) bar is not met; the compiler gain on P7 is 5.65%
  (independent P6 cross-check 1.0625x / 3.9015 s), not the 9.49% measured on
  the pre-P7 model, because P7 removed the branch-heavy commit loop where GCC
  lost most. Stable on both images. P6's GCC PGO on the same model is
  2.976 s / 4.29x but workload-trained.

## P7 fusion recalibration (post-P7, clang)

Rebuilt the EIR from the frozen Stage 1 IR and re-swept the builder:
`max-expr-ops` 32/64/128/256 and cost budget 4/6/8 x fanout 4/8 (9 points,
200k prefix, clang + P7 defaults, cap 35/192). No candidate reaches +1%
(best budget4/fanout4 +0.11%), so no full-NPC run and no parameter change:
**fusion policy unchanged after P7** (64 / 6 / 8). Budget 4 cuts A 14.5% and
`.text` 2.9% but wall is flat; max-expr 32 loses 3.3%, 128/256 lose
1.9%/0.3%; fanout 4 alone loses 2.2%. Script `bench/p7_fuse_gen.py`, data
`out/p7/fuse/`, screens `bench/results/p7/fuse-pfx-*`.

## Rules in force

`-j2` builds under `build.lock`; timed runs under `bench.lock` with a
dedicated core; discard `wall/user >= 1.15`; stop below 6 GB free.
Correctness bit-identical; >=1% per item; >=3% cumulative.
