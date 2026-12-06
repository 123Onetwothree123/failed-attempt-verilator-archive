# P10 status: cost model + compile-time autotune

Branch `p10`, worktree `/home/abc/gsim-sv-proto-p10`, base master `e06d445`
(P7 frozen: g192, maskor, lazy-pre, commit-changed).  No upstream/PR work.

## Done

- `P10-PROGRAM.md`: parameter space, feature definitions, model form, budget,
  cache, validation and gates.
- `bench/p10_features.py`: structural features (M/F/fields/C/groups/active
  words, op-class histogram, width classes, wide ops, per-group in/out field
  counts) and dynamic pass-profile parser (A, checks, changes, evals, calls,
  exec, active groups, branch estimate).
- `bench/p10_model.py`: NNLS cost model, two-stage static predictor, holdout
  and top-k report.
- `bench/p10_autotune.py`: feature dump, group-cap calibration, lever
  calibration, and the budgeted autotune loop with cache.
- `release/build.sh --autotune [--budget S]`: opt-in early exit; default path
  is unchanged.

## Result

- Calibration: 25 measured points (P7 fusion 9, group cap 8, codegen levers
  8); NNLS fit 2.7% train RMSE, 6-point holdout 2.3% mean / 3.8% max.
- Both images autotuned, 8 candidates each, 3-round full A/B plus an
  independent 10-round confirmation.  Primary selects `settle-chunk 2`
  (3.856 -> 3.793 s, 1.0166x; 1.0101x pooled over 13 paired rounds).
  Variant keeps g192 (3-round 1.0056x below the gate; 10-round 1.0111x,
  held-out tail 1.0121x).
- Model is ranking-only on the LTO screens: top-1/top-2 0/2, so the tuner
  always measures the chunk seeds and decides on the full A/B.
- `AUTOTUNE.md`, `P10-REPORT.md` and `bench/results/p10/` hold the method,
  numbers and raw JSON.

## Measurement discipline

Builds under `build.lock`, `-j2`; timing under `bench.lock` on core 17;
discard `wall/user >= 1.15`; stop under 6 GB free.
