# P10 status: cost model + compile-time autotune (negative on wall, default kept)

Branch `p10`, worktree `/home/abc/gsim-sv-proto-p10`, base `e06d445` merged
with P8 release `3a1f501` (plain clang `-O3 -flto`, PGO+v3).  No upstream/PR.

## Delivered

- `P10-PROGRAM.md`, `P10-REPORT.md`, `AUTOTUNE.md`.
- `bench/p10_features.py`: structural features and pass-profile dynamics.
- `bench/p10_model.py`: NNLS cost model, static predictor, holdout/top-k.
- `bench/p10_autotune.py`: feature cache, 210-point pool reduction, prefix
  screen, top-2 full A/B, 15-round `confirm`, budget/autotune locks.
- `release/build.sh --autotune [--budget S]`: opt-in; default path unchanged.

## Result

- Model: 5-term NNLS, out-of-sample mean 2.3% / max 3.8%.
- Model top-1 0/2, top-2 0/2 on the final LTO candidate sets: not
  decision-capable below 1% (no layout term; chunk2/chunk8 inversion).
- Primary: best confirmed 0.9984x; variant: 1.0015x.  No image gains >=1%.
  Both no-regression, correctness bit-identical.  **Default g192 stays.**
- Autotune work 120.6 s primary / 132.8 s variant, under the 600 s budget;
  lock waits reported separately.

## Artifacts

`bench/results/p10/`: calibration-fusion/caps/levers/lto, model.json,
lto-sweep.json, autotune-primary/variant.json, ab15-*.json, validations.
