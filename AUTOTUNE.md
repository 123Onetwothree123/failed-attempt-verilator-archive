# AUTOTUNE: P10 cost model and compile-time parameter search

Status: P10, base master `e06d445` (P7 frozen model).  This document describes
the opt-in `release/build.sh --autotune` path.  The default build is
unchanged: g192, `maskor`, `lazy-pre`, `commit-changed`, clang `-O3`.

## What it does

Given one design IR (v1 IR, default `out/stage1/npc-n1.ir.json`), the tuner
chooses codegen parameters instead of assuming the NPC-tuned defaults:

1. build the default model (g192/maskor/lazy-pre/commit-changed) and measure
   a 200k-cycle prefix;
2. extract structural features and one pass profile for the default model;
3. score the feasible parameter pool with the cost model;
4. build, measure and golden-check 6-10 model candidates;
5. run a full-image interleaved A/B for the best measured candidates;
6. keep a candidate only if it is bit-identical and at least 1% faster than
   the default; otherwise keep the default.

`autotune.json` records the features, model, candidates, predictions,
measurements, selected binary/model and the reason.  A cache hit needs no
rebuild.

## Parameter space

| parameter | values | owner |
|---|---|---|
| `max-expr-ops` | 32, 64, 128 | `gen.eir.build` |
| `cost-budget` | 4, 6, 8 | `gen.eir.build` |
| `cost-max-fanout` | 4, 8 | `gen.eir.build` |
| group op cap | 128, 160, 192, 224, 256 | `gen.eir.group --cap-ops` |
| `settle-chunk` | 2, 4, 8 | `gen.eir.codegen` |
| `activation` | branch, maskor | `gen.eir.codegen` |
| `commit` | scan, candidates | `gen.eir.codegen` |
| `lazy-pre` | on, off | `gen.eir.codegen` |

The full grid is 3x3x2x5x3x2x2x2 = 2,160 points.  The tuner never builds
all of them.  It evaluates the fusion axis (7 points), the group-cap axis (5
points) and the codegen axis (6 points) separately with structural features,
combines their features for the full 210-point pool, and then builds only the
top 6-10 diverse candidates.

## Structural features

From the EIR, groups file and generated model:

- `M`, `F`, `n_fields`, `C`, `C_state`, `groups`, `active_words`,
  `model_bytes`;
- primitive op-class histogram (`and`, `or`, `add`, `mux`, `eq`, shift, ...)
  over every node expression and sink;
- width classes (<=64, 65..128, >128 bit) and `wide_ops`;
- per-group input field count, output field count, state input count and op
  count (min/median/max/mean).

## Dynamic features

From a `--pass-profile` build on the 200k prefix (not `perf`; this host has no
usable PMU):

- `A`: executed primitive ops per step;
- `exec`: group executions per step; `active_groups`: groups executed at
  least once;
- `checks`: settle word checks + bit checks per step (pre/post split);
- `changes`: register changes per step; `evals`: register evaluations per
  step (the commit scan length);
- `calls`: `settle()` calls per step; `chunk_calls`: settle chunk calls;
- `branches_est`: checks + group executions + commit candidates.  This is a
  codegen count, not a hardware branch-miss counter.

## Model

Per-step time:

```
T_step = c0 + c_op*A + c_field*changes + c_check*checks
           + c_commit*commits + c_call*calls
```

with `commits = changes` for producer-side commit (`--commit-changed`) and
`commits = evals` for the old scan.  Coefficients are fitted by
non-negative least squares on measured 200k-prefix points.  Branch activation
is penalised by the measured Stage 4b 1.14x factor because the five-term model
has no branch-miss term.

A second, structural fit predicts `A` and `checks` from the static features,
so candidates that were not built can be ranked.  It is explicitly
"ranking-only": the prefix measurement is always the primary screen.

Calibration points: the P7 fusion sweep (9 points), the group-cap curve
(g64..g320, 8 points) and the codegen lever curve (lazy/commit/chunk/
activation, 8 points), all on the frozen P7 defaults, clang `-O3`, 200k
prefix.  Holdout points are reported separately.

## Budget and cache

- Default budget: 600 s (`--budget S`); at expiry the tuner stops and keeps
  the default.  PGO training is not in this budget.
- Cache root: `out/p10/cache/` (override with `P10_CACHE`).
- Keys: EIR cache by v1-IR sha + fusion params; groups by EIR sha + cap;
  model by EIR sha + groups sha + full codegen param hash; binary by model.
- `autotune.json` is written under `$OUT/autotune/` (default
  `out/release/autotune/`).
- A second run on the same design/params is a cache hit; only prefix/full
  runs repeat if a fresh measurement is requested.

Builds use `flock /home/abc/gsim-probe/build.lock -j2`; timing uses
`flock /home/abc/gsim-probe/bench.lock` with `taskset -c 17`.  A timed run is
discarded if `wall/user >= 1.15` or the UART golden differs.

## Usage

```sh
# default g192 build (unchanged)
./release/build.sh

# autotune, 10 minute budget, primary image
./release/build.sh --autotune --budget 600

# second image
AUTOTUNE_KIND=variant ./release/build.sh --autotune

# explicit inputs
AUTOTUNE_IR=/path/to/design.ir.json \
AUTOTUNE_IMAGE=/path/to/image.bin \
AUTOTUNE_CYCLES=1685195 \
AUTOTUNE_GOLDEN=<uart sha256> \
./release/build.sh --autotune
```

`--autotune` is single-thread only and does not run PGO.  The selected model
and binary are copied to `$OUT/model` and `$OUT/npc`, so the rest of the
release flow is unchanged.

## Known failure modes

- **No PMU.** Branch/cache miss terms are absent; activation changes are
  handled by a fixed measured factor, not a fitted branch coefficient.
- **Prefix vs full image.** The 200k prefix ranks candidates; the full-image
  A/B is the decision.  A candidate that wins the prefix but not the full
  image is rejected (this already happened with P7-F hot-group ordering).
- **Workload-specific PGO.** The autotuner never trains PGO; a profile from a
  different image can change the optimum.
- **Codegen-time cost.** EIR/group/model regeneration dominates on large
  designs; the budget guard may fall back before all candidates are built.
- **Designs unlike the NPC.** Coefficients are calibrated on the NPC; the
  structural model is a ranker, not a portable absolute-time predictor.
- **Group cap granularity.** The cap is an op cap; a design with no natural
  cut near the cap can make several caps equivalent.
