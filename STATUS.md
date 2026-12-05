# P6 status: compiler wins, codegen/layout/storage negative

Date: 2026-12-06. Branch `p6`, worktree `/home/abc/gsim-sv-proto-p6`.
Base `7970ffd` (Stage 4b: maskor default, g192 default). Full details and
reproduction commands: `P6-REPORT.md`.

## Result

Plain **clang 23 `-O3`** is the only kept lever: **4.583 s**, **2.787x
Verilator**, **0.625x GSIM**, +9.49% over GCC `-O3` on the primary image and
+9.44% on `microbench_variant_test4x`. `.text` 1,040,743 B (-28.6%), compile
CPU 13.9 s (-3.6x), RSS 136,108 KiB.

Separately, **GCC PGO** (200k-cycle workload-specific training) reaches
**4.460 s / 2.885x Verilator / 0.649x GSIM**, +12.7% over GCC plain and
+3.60% over clang plain (+3.65% on the variant image).

All P6-B..F codegen, layout and storage items are NO-GO:

| item | measured | status |
|---|---:|---|
| BOLT | tools not installed | skipped |
| field-width compaction | -3.60% (g320), -21.49% (g192) | revert |
| huge pages (`MADV_HUGEPAGE`) on mem vectors | -0.97% / -1.19% | revert |
| state THP on heap arena | +1.29% vs heap, -0.26% vs stack | revert |
| state THP on stack object | -1.62% | revert |
| chunk prefetch | -0.30% | revert |
| hot sections (`hot` on settle) | -0.18% | revert |
| group order, hot first | -0.95% | revert |
| group order, cold first | -0.90% | revert |
| explicit SIMD / no-vector ablation | <=0.46% headroom | no change |
| clang PGO | +0.24% | revert |
| clang `-march=native` | +1.00% (3r), +0.84% (5r) | below gate, host-specific |
| `-fno-pie/-fno-stack-protector/-fno-plt` | -0.39% to +0.83% | revert |
| `-fno-exceptions -fno-rtti [-fno-unwind-tables]` | +0.01% / +0.09% | revert |

## Correctness

Every measured binary: full-image UART sha `0a299bbf...`, `HIT GOOD TRAP`,
1,510,403 cycles, 415,168 instructions; 200k prefix sha `1d40202d...`.
No isolated trial had `wall/user >= 1.15` in the reported rounds.

## Gate

- Per-item >=1%: clang and GCC PGO pass; everything else fails.
- Plain cumulative >=3%: **PASS, +9.49%** (clang `-O3`).
- Best plain portable: `clang++ -O3 -std=c++17`.
- Best PGO: `g++ -O3 -std=c++17` + 200k-cycle GCC profile.
- Time box: within 3 days.

## Artifacts

- `P6-PROGRAM.md`, `P6-REPORT.md`, this file.
- `bench/p6_build.py` (plain/PGO build wrapper, build lock, metrics).
- `bench/p6_ab.py` (whole-trial bench lock, core pin, golden check, RSS).
- `bench/p6-negative-options.patch` (default-off codegen experiments used
  for P6-C/D/E/F; final tree is unchanged from `7970ffd` codegen).
- Raw rounds: `bench/results/p6/` (`ab.json` per comparison).
