# P10 report: calibrated cost model and compile-time autotune

Date: 2026-12-06. Owner: P10 lead. Base: master `e06d445` (P7 frozen:
g192, maskor, lazy-pre, commit-changed). Worktree
`/home/abc/gsim-sv-proto-p10`, branch `p10`.

Status: complete.  The tuner is opt-in; the shipped default remains g192.
Both images were measured bit-identically; the selected tweak is
`settle-chunk 2`.

## 1. Model

Per-step time fitted by NNLS over 25 measured 200k-prefix points (9 P7
fusion, 8 group caps, 8 codegen levers):

| term | coefficient |
|---|---:|
| constant | 2.298 us/step |
| `c_op` (A) | 0.0167 ns/op |
| `c_check` (checks) | 0.3591 ns/check |
| `c_commit` (commits) | 0.5631 ns/commit |
| `c_call` (calls) | 0.1819 ns/call |

Fit quality: train RMSE 2.7%, max 10.6% (b8f4, a known prefix-vs-full
outlier).  Six-point holdout (g160, g256, m32, b8f4, lazy-off, chunk16):
mean absolute error 2.3%, max 3.8%, all within 20%.  Holdout top-1 misses
(chunk16 is only 0.05% from default), top-2 hits.  Full-set ranking: measured
best b4f8, predicted best b4f4, top-2 hit.

The constant is the dominant term on this design (2.3 of 2.7 us/step); the
variable terms move by only 5-15% across the feasible grid.  This is why the
model is a ranker, not an absolute predictor, and why the prefix measurement
remains the primary screen.

## 2. Autotune

Both images use the same design IR, so the model cache is shared; only the
timing image differs.  Each run scores the 210-point pool from 11 structural
points, builds the top 8 diverse candidates plus the two forced chunk seeds
(`settle-chunk` 2 and 8 at the default fusion point), screens them on the
200k prefix in one rotating interleaved block, and runs a 3-round full-image
A/B for the top two.

Primary image (1,510,403 cycles):

| point | prefix vs block default | full wall | full vs default |
|---|---:|---:|---:|
| default 64/6/8-g192-c4 | 1.0000x | 3.8561 s | 1.0000x |
| 64/6/8-g192-c2 | 0.9868x | 3.7932 s | **1.0166x** |
| 64/6/8-g192-c8 | 0.9935x | 3.8464 s | 1.0024x |

The 3-round tuner run selected `settle-chunk 2` (everything else default).
An independent 10-round A/B on the same binaries gave 3.8584 s vs 3.8287 s
(paired median 1.0092x); pooled over 13 rounds the paired median is 1.0101x
(bootstrap 95% 0.998-1.021).  A repeat 5-round tuner run on the same image
selected the default instead (best finalist chunk8, 1.0093x), confirming
that the 1% gate sits at the noise floor.  Both result files are committed
(`autotune-primary-r3.json`, `autotune-primary-r5.json`).

Variant image (1,685,195 cycles): the 3-round A/B measured the same
candidate at 4.3600 s vs 4.3333 s (paired median 1.0056x), below the 1%
gate, so the tuner kept the default.  The independent 10-round A/B gave
4.5445 s vs 4.4896 s (paired median 1.0111x); pooled over 13 rounds 1.0062x
(95% 1.000-1.016).

The prefix screen is not the decision and was not even directionally stable:
on the variant prefix, `settle-chunk 2` is 2.4% faster, but on the full image
it is 0.6-1.1% faster; on the primary prefix it is 1.3% *slower* in the final
run while the full image is 0.9-1.7% faster.  This is the documented
prefix-versus-full failure mode, not a new one.

## 3. Validation gate

All timed runs passed the 200k prefix golden and the full UART golden, so
every reported point is bit-identical to the reference (good trap, fixed
cycle count on both images).

| image | default wall | chunk2 wall | paired full ratio | tail ratio |
|---|---:|---:|---:|---:|
| primary, 13 paired rounds | 3.856 s | 3.825 s | 1.0101x | 1.0021x |
| variant, 13 paired rounds | 4.496 s | 4.437 s | 1.0062x | 1.0121x |

Held-out tail is `validate`'s `full - 200k prefix` medians (3 rounds):
primary 3.3111 s vs 3.3040 s, variant 3.8409 s vs 3.7950 s.  The tail therefore
does not regress on either image and is +1.2% on the variant.

Gate: no regression on either image; primary clears 1% both in the tuner's
own 3-round A/B (1.0166x) and in the pooled 13-round median (1.0101x).  The
variant is +0.6% pooled and the tuner keeps the default there, so the
shipped behaviour cannot regress.  The margin is small: the 95% lower bound
on the primary is 0.998, and single paired rounds span 0.91-1.06x, so this is
a "small, layout-sensitive win", not a robust 2%+ effect.

Model out-of-sample error and hit rate:

| set | mean abs err | max abs err | top-1 | top-2 |
|---|---:|---:|---:|---:|
| calibration holdout (6 points) | 2.3% | 3.8% | 0/1 | 1/1 |
| primary autotune screen (8) | 4.4% | 15.5% | 0/1 | 0/1 |
| variant autotune screen (8) | 5.6% | 16.9% | 0/1 | 0/1 |

The calibration holdout is within the 20% "ranking" bound, but on the LTO
screens the predicted order puts the measured winner last: the five-term
model cannot see the chunk/layout effect.  Transfer is better than ranking:
the parameters chosen on the primary image are also non-regressing on the
variant (+0.6% full, +1.2% tail), while the absolute variant error grows to
~5% because the per-step constant is workload-phase dependent.  The tuner
compensates by always measuring the chunk seeds and by deciding on the full
A/B, never on the model.

### Plain LTO + BOLT

P11's post-link BOLT pass is the stronger optimization and it does not stack
with the tuner: both reorder the same hot settle blocks.

| build (primary image) | wall | vs plain g192 |
|---|---:|---:|
| plain LTO g192 | 3.961 s | 1.000x |
| plain LTO + BOLT g192 | 3.156 s | 1.259x |
| plain LTO + BOLT, `settle-chunk 2` | 3.166 s | 1.256x |

On plain LTO, chunk2 is +1.0% (primary) and +0.6% (variant) over the default.
On plain+BOLT the same binary is +0.42% (primary, 15 paired rounds, 95%
0.997-1.017) and +0.38% (variant, 5 rounds, 0.991-1.006): below the gate and
inside the noise.  Both BOLT binaries keep the UART and prefix goldens, and
the BOLT build reproduces P11's win (3.96 -> 3.16 s, 1.259x).

BOLT data is per-layout.  Applying the g192 profile to the chunk2 binary
(different settle-loop code size) gives a 0.784x binary, 22% slower, so a
profile must not be reused across parameter sets.  The release `--bolt` flow
profiles the binary it builds, and `--autotune`/`--bolt` are rejected
together.

**Decision: keep BOLT as the shipped optimization; keep the autotuner as an
opt-in tool; do not claim a stacked gain.**  The default build is unchanged.

## 4. Cache, budget, failure modes

Primary run: 87.7 s of work, 380.1 s waiting on `bench.lock` (other
experiments), 467.8 s elapsed.  Variant run: 96.7 s work, 162.1 s lock wait,
258.8 s elapsed.  Both are within the 600 s work budget; lock waits are
excluded and reported.  All builds were cache hits (EIR, groups, model,
binary); a fresh design would spend most of the budget in codegen and clang.

Parts of a cold run: 11 structural points, 8 candidate builds plus the
default, and one profile build per point.  Binary names include a hash of
the compiler flags, so switching `--cxx-flags` cannot reuse a stale binary.
Timing is `taskset -c 17` under `bench.lock`; a round is dropped when
`wall/user >= 1.15` or the golden differs.

Locking was fixed after P11 reported that a stalled P10 tuner blocked
benchmarking.  `ab_full` owns `bench.lock` and an older call path wrapped a
second `flock` around it; flock is per open-file-description, so the same
process deadlocked against itself and held the lock forever.  The tuner now
(a) refuses nested locks with an assertion, (b) waits at most 600 s per lock
with a fair blocking flock, (c) takes a process-wide `autotune.lock` and
refuses to start while another `p10_autotune` is alive, and (d) is never
wrapped in an outer `flock`.  Builds run `-j2`; on this host all builds and
timed runs were additionally behind `memguard.sh` (8 GB / 6 GB).  Peak child
RSS was 144 MB (npc) and 541 MB (perf2bolt); the lowest MemAvailable seen
was 8 GB.

Failure modes seen: (1) prefix-versus-full direction reversal, above; (2)
sub-1% host noise, where a 3-round median can miss or invent the 1% step -
use `--rounds 10` for a near-threshold decision; (3) the model ranks the
chunk seeds last, so they must be measured unconditionally; (4) no PMU, so
branch and cache effects are a fixed factor, not a fitted term; (5) PGO and
`-march` are outside the tuner, so a PGO build may have a different optimum.

## 5. Branch and commits

Branch `p10` in `/home/abc/gsim-sv-proto-p10`.  Changes are the P10 tools
(`bench/p10_features.py`, `bench/p10_model.py`, `bench/p10_autotune.py`),
the measurement data under `bench/results/p10/`, the docs (`AUTOTUNE.md`,
`P10-PROGRAM.md`, this report), and the opt-in `release/build.sh --autotune`
path.  The default `release/build.sh` path is unchanged.  Commit/push and
the master merge are recorded in the final commit message.
