# AUTOTUNE: P10 cost model and compile-time parameter search

Status: P10.  Branch base `e06d445` (P7 frozen model), merged onto master with
P8.  This document describes the opt-in `release/build.sh --autotune` path.
P10 does not change the default build: g192, `maskor`, `lazy-pre`,
`commit-changed`, with the release plain flags (`clang++ -O3 -std=c++17
-flto` on master after P8).

## What it does

Given one design IR (v1 IR, default `out/stage1/npc-n1.ir.json`), the tuner
chooses codegen parameters instead of assuming the NPC-tuned defaults.  The
default compiler flags are the release plain flags, `clang++ -O3 -std=c++17
-flto`; override with `--cxx-flags`:

1. build the default model (g192/maskor/lazy-pre/commit-changed) and measure
   a 200k-cycle prefix;
2. extract structural features and one pass profile for the default model;
3. score the feasible parameter pool with the cost model;
4. build, measure and golden-check 6-10 model candidates, always including
   `settle-chunk` 2 and 8 at the default fusion point (the model has no
   layout term and LTO can invert the chunk ranking);
5. run a full-image interleaved A/B for the best measured candidates;
6. keep a candidate only if it is bit-identical and at least 1% faster than
   the default; otherwise keep the default.

Holdout protocol: tuning uses the first 200k cycles.  The full-image A/B
includes the held-out segment (200k -> full); `autotune validate` additionally
measures the tail as `full - 200k prefix` for the default and one candidate,
and the other image is used as a transfer check.

`autotune.json` records the features, model, candidates, predictions,
measurements, selected binary/model and the reason.  A cache hit needs no
rebuild.

## Results (NPC, both images)

Tuning uses the first 200k cycles; the 200k -> full segment is held out.
Primary: `microbench-riscv64gc-npc.bin`, 1,510,403 cycles.  Variant:
`bench/data/microbench_variant_test4x.bin`, 1,685,195 cycles.  All binaries
are built with the release flags (`-O3 -std=c++17 -flto`) and pass the full
UART and 200k prefix goldens.

On the primary image the 3-round full A/B selected `64/6/8-g192-c2`
(`settle-chunk 2`, everything else default): 3.8561 s vs 3.7932 s, paired
median 1.0166x.  An independent 10-round A/B on the same binaries gave
3.8584 s vs 3.8287 s (paired median 1.0092x); pooled over all 13 rounds the
paired median is 1.0101x (bootstrap 95% 0.998-1.021).  Held-out tail
(`full - prefix`): 3.3111 s vs 3.3040 s (paired median 1.0021x).

On the variant image the 3-round A/B measured the same candidate at
4.3600 s vs 4.3333 s (paired median 1.0056x), below the 1% gate, so the
tuner returned the default.  The independent 10-round A/B gave 4.5445 s vs
4.4896 s (paired median 1.0111x); pooled over 13 rounds 1.0062x (95%
1.000-1.016).  Held-out tail: 3.8409 s vs 3.7950 s (paired median 1.0121x).
The configuration selected on the primary image therefore transfers to the
second image without a regression.

| image | default wall | chunk2 wall | paired full ratio | tail ratio |
|---|---:|---:|---:|---:|
| primary (13 paired rounds) | 3.856 s | 3.825 s | 1.0101x | 1.0021x |
| variant (13 paired rounds) | 4.496 s | 4.437 s | 1.0062x | 1.0121x |

Walls are the per-side medians; ratios are medians of the per-round paired
ratios, so they differ slightly from the ratio of the two wall columns.

The effect is 0.5-1%, i.e. at the noise floor of this host.  Paired single
rounds span 0.91-1.06x from code layout and scheduler effects, so a 3-round
median can miss or invent a 1% step.  A repeat 5-round tuner run on the
primary image selected the default (best finalist 1.0093x), while the
3-round run selected chunk2: the 1% gate is threshold-unstable at this
effect size.  `--rounds 3` is a screen; use `--rounds 10` before shipping a
near-threshold choice.  Both `autotune.json` files are kept under
`bench/results/p10/autotune-primary-r{3,5}.json`.

Model error on these runs: the 6-point calibration holdout has 2.3% mean
absolute error (3.8% max, top-2 hit).  On the LTO autotune screens the
absolute error is 2.3% median / 4.4% mean (primary) and 4.7% median / 5.6%
mean (variant), but the predicted order puts the measured winner last on
both images: top-1 0/2, top-2 0/2.  The pool winner is a layout/chunk effect
the five-term model does not represent, which is why the tuner always
measures `settle-chunk` 2 and 8 at the default fusion point and why the full
A/B, not the model, decides.

### BOLT (P11) does not stack

BOLT reorders the same hot settle blocks that the tuned `settle-chunk`
changes, so the two optimizations overlap instead of adding:

| build (primary image) | wall | vs plain g192 |
|---|---:|---:|
| plain LTO g192 | 3.961 s | 1.000x |
| plain LTO + BOLT g192 | 3.156 s | 1.259x |
| plain LTO + BOLT, `settle-chunk 2` | 3.166 s | 1.256x |

The chunk2 gain is +1.0% on plain LTO but +0.4% on BOLT (primary: 15 paired
rounds, 1.0042x, bootstrap 95% 0.997-1.017; variant: 5 rounds, 1.0038x,
0.991-1.006).  That is below the 1% gate and inside the per-round noise
band.  Conclusion: ship the P11 BOLT build; keep autotune as an opt-in tool,
but do not expect its gain on top of BOLT.

BOLT profiles are layout-specific.  Reusing the g192 profile on the chunk2
binary (whose settle loops have a different code size) produced a 0.784x
binary, 22% slower.  The release `--bolt` flow profiles the binary it just
built, so this is only a warning against sharing a profile across parameter
sets; `--autotune` and `--bolt` are mutually exclusive.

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
prefix.  Holdout points are reported separately.  The model is calibrated on
non-LTO `-O3`; the autotune A/B uses the release `-flto` flags on both sides,
a constant ~0.5% offset that does not change the ranking.

## Budget and cache

- Default budget: 600 s (`--budget S`) of autotune work; lock waits caused by
  other experiments are excluded from the budget and reported separately.
  At expiry the tuner stops and keeps the default.  PGO training is not in
  this budget.
- Cache root: `out/p10/cache/` (override with `P10_CACHE`).  A second run
  with the same IR, image kind, budget and model coefficients is a
  `autotune.json` cache hit; use `--force` to remeasure.
- Keys: EIR cache by v1-IR sha + fusion params; groups by EIR sha + cap;
  model by EIR sha + groups sha + full codegen param hash; binary by model.
- `autotune.json` is written under `$OUT/autotune/` (default
  `out/release/autotune/`).

Builds use `flock /home/abc/gsim-probe/build.lock -j2`; timing uses
`flock /home/abc/gsim-probe/bench.lock` with `taskset -c 17`.  A timed run is
discarded if `wall/user >= 1.15` or the UART golden differs.

Concurrency: the tuner takes `/home/abc/gsim-probe/autotune.lock` for the
whole process and refuses to start (exit 3) if another `p10_autotune` is
alive.  Each timed helper takes `bench.lock` exactly once, with a 600 s wait;
locks are never nested, and a re-entry raises instead of self-deadlocking.
Do not wrap the command in an outer `flock`.  On this host, builds and timed
runs were additionally wrapped in `/home/abc/gsim-probe/memguard.sh` (8 GB
build, 6 GB run); peak child RSS was 144 MB and the lowest MemAvailable seen
was 8 GB.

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
  image is rejected (this already happened with P7-F hot-group ordering and
  again here: `settle-chunk 2` won the variant prefix by 2.4% but the full
  image by only 0.6-1.1%).
- **Sub-1% noise.** A single paired round on this host spreads 0.91-1.06x
  because the 9 MB generated model is layout-sensitive.  A 3-round A/B is
  enough to reject a clear regression, not to certify a 1% win.
- **Workload-specific PGO.** The autotuner never trains PGO; a profile from a
  different image can change the optimum.
- **Codegen-time cost.** EIR/group/model regeneration dominates on large
  designs; the budget guard may fall back before all candidates are built.
- **Designs unlike the NPC.** Coefficients are calibrated on the NPC; the
  structural model is a ranker, not a portable absolute-time predictor.
- **Group cap granularity.** The cap is an op cap; a design with no natural
  cut near the cap can make several caps equivalent.

## Measured result on the NPC (negative)

The full search was run on two images under the release plain flags
(`clang++ -O3 -std=c++17 -flto`).  No candidate cleared +1% after
confirmation: primary best 0.9984x / 0.9984x, variant best 1.0015x
(15 rounds).  Default g192 is kept.  `-flto` absorbs the sub-1% codegen gains
that are visible on the non-LTO build, and the five-term model has no
code-layout term for the chunk-size inversion.  See `P10-REPORT.md`.

Use `autotune confirm --out DIR --rounds 15` after a run that selects a
candidate: the 3-5 round screen on this shared host has 1-2% outliers, so a
candidate survives only if the longer confirmation is still >=1%.

## Cache hit

A second `run` with the same IR, image kind, budget and model coefficients
returns the existing `autotune.json` in under 5 seconds.  Use `--force` to
remeasure.  The measured warm-cache autotune (8 candidates, cached builds)
is about 30 s plus the final A/B.
