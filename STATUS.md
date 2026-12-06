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

## In progress

- Calibration: 9 P7 fusion points already extracted; group-cap curve
  (g64..g320) and codegen lever curve (lazy/commit/chunk/activation) are being
  measured with the frozen P7 defaults on core 17.
- Then: refit with all points, run autotune on the primary and variant images,
  full A/B gate, AUTOTUNE.md and final report.

## Measurement discipline

Builds under `build.lock`, `-j2`; timing under `bench.lock` on core 17;
discard `wall/user >= 1.15`; stop under 6 GB free.
